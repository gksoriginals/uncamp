import type { Dirent } from "node:fs";
import { readFile, readdir } from "node:fs/promises";
import { createHash, randomUUID } from "node:crypto";
import { atomicWriteText, SchemaError, statePath, withFileLock, redactText } from "./core.js";
import { processFact, identityMatches, stopProcess, listeningPid, type ProcessFact } from "./workloads.js";
import { readMemory, noteName } from "./memory.js";

type Decision = { action: "stop" | "keep" | "handle"; basis: string; user_confirmation?: string };
export type Resource = {
  id: string;
  name: string;
  location: string;
  process?: ProcessFact;
  decision?: Decision;
  /** Count of changes to an already recorded decision; a structural learning signal. */
  decision_revisions?: number;
  result?: { status: "handled" | "unresolved"; evidence: string; at: string; trash_destination?: string; matched_expectation?: boolean };
};
export type Review = { summary: string; candidates_reconciled: true; gaps: string[] };
type Discovery = "partial" | "agent_reported" | "not_reported";
export function discoveryCoverage(session: { review?: Review }): Discovery {
  return session.review ? (session.review.gaps.length ? "partial" : "agent_reported") : "not_reported";
}
/** Agent-supplied answer to "did this task produce reusable guidance?". Code checks shape and note existence only. */
export type Learning = { memory_notes: string[]; no_note_reason?: string };
type LearningRecord = Learning & { written_this_task: string[]; signals: string[] };
export type Session = { review?: Review; learning?: LearningRecord; memory_writes?: string[]; resources: Resource[]; ended_at?: string; next_session_id?: string };
/**
 * Structural facts that often mean reusable guidance exists. They prompt the agent; they never
 * choose what to write, and they do not inspect resource kinds or free text.
 */
export function learningSignals(session: Session, guidanceNotes: number): string[] {
  const signals: string[] = [];
  for (const r of session.resources) {
    if (r.decision_revisions) signals.push(`decision_revised: ${r.name}`);
    if (r.result?.matched_expectation === false) signals.push(`outcome_differed: ${r.name}`);
  }
  if (guidanceNotes === 0 && session.resources.length) signals.push("no_project_guidance: resources were handled with no memory notes in this project");
  return signals;
}
export function learningPrompt(signals: string[]) {
  return "Before uncamp_finish_session, decide whether this task produced reusable guidance (a user correction, an unexpected outcome, a resource no note covers, a procedure worth repeating). Write or update notes through the memory-writer skill and pass learning.memory_notes, or pass learning.no_note_reason." +
    (signals.length ? ` Signals in this task: ${signals.join("; ")}. Address each in a note or in the reason.` : "");
}
export function sessionId(id?: string) {
  const value = id || process.env.CODEX_THREAD_ID || process.env.CURSOR_SESSION_ID || process.env.CLAUDE_SESSION_ID;
  if (!value || !/^[a-zA-Z0-9_-]{1,120}$/.test(value))
    throw new SchemaError("a stable session_id is required (letters, numbers, underscores or hyphens)");
  return value;
}
async function sessionFile(root: string, id: string) {
  return statePath(root, "sessions", sessionId(id) + ".json");
}
export async function getSession(root: string, id: string): Promise<Session> {
  try {
    const data = JSON.parse(await readFile(await sessionFile(root, id), "utf8"));
    if (!data || !Array.isArray(data.resources)) throw new SchemaError("unsupported session file; use a new task session ID");
    return data;
  } catch (e: any) {
    if (e.code !== "ENOENT") throw e;
    return { resources: [] };
  }
}
/** Resolve a conversation/task seed without changing historical records. */
export async function activeSession(root: string, seed: string): Promise<string> {
  let id = sessionId(seed);
  const visited = new Set<string>();
  for (;;) {
    if (visited.has(id)) throw new SchemaError("cyclic task history; use a new session ID and report the gap");
    visited.add(id);
    const saved = await getSession(root, id);
    if (!saved.ended_at) return id;
    // Stable across reconnects and concurrent callers, including pre-successor records.
    const successor = saved.next_session_id ?? createHash("sha256").update(JSON.stringify([root, id, saved.ended_at])).digest("hex").slice(0, 32);
    id = sessionId(successor);
  }
}
/** Read-only historical summaries. The cursor binds to the complete current snapshot. */
export async function previousSessions(root: string, currentId: string, cursor?: string, limit = 20) {
  if (!Number.isInteger(limit) || limit < 1 || limit > 100) throw new SchemaError("history_limit must be 1..100");
  const dir = await statePath(root, "sessions");
  let entries: Dirent[];
  try { entries = await readdir(dir, { withFileTypes: true }); }
  catch (e: any) { if (e.code === "ENOENT") entries = []; else throw e; }
  type Entry = { discovery?: Discovery; review?: Review; session_id: string; resource?: Resource; ended_at?: string; unsupported_file?: string };
  const records: Entry[] = [];
  for (const entry of entries.sort((a, b) => a.name.localeCompare(b.name))) {
    if (!entry.name.endsWith(".json") || entry.name === currentId + ".json") continue;
    await statePath(root, "sessions", entry.name); // Redirected state fails closed even off-page.
    const id = entry.name.slice(0, -5);
    try {
      if (!entry.isFile() || !/^[a-zA-Z0-9_-]{1,120}$/.test(id)) throw new SchemaError("unsupported session file");
      const saved = await getSession(root, id);
      if (!saved.resources.every(r => r && typeof r.id === "string" && typeof r.name === "string" && typeof r.location === "string"))
        throw new SchemaError("unsupported session file");
      const base = { session_id: id, discovery: discoveryCoverage(saved), ...(saved.review ? { review: saved.review } : {}), ...(saved.ended_at ? { ended_at: saved.ended_at } : {}) };
      if (!saved.resources.length) records.push(base);
      for (const r of saved.resources) records.push({ ...base, resource: r });
    } catch (e) {
      if (e instanceof SyntaxError || (e instanceof SchemaError && e.message.startsWith("unsupported session file")))
        records.push({ session_id: id, unsupported_file: entry.name });
      else throw e;
    }
  }
  const snapshot = createHash("sha256").update(JSON.stringify([root, currentId, records])).digest("hex");
  let offset = 0;
  if (cursor) {
    try {
      const parsed = JSON.parse(Buffer.from(cursor, "base64url").toString());
      if (parsed.snapshot !== snapshot) throw new Error();
      offset = parsed.offset;
      if (!Number.isSafeInteger(offset) || offset < 0 || offset >= records.length) throw new Error();
    } catch { throw new SchemaError("history changed or invalid cursor; restart discovery"); }
  }
  const page = records.slice(offset, offset + limit);
  const sessions: { discovery?: Discovery; review?: Review; session_id: string; ended_at?: string; resources: ReturnType<typeof historicalSummary>[] }[] = [];
  const unsupported_files: string[] = [];
  for (const row of page) {
    if (row.unsupported_file) { unsupported_files.push(row.unsupported_file); continue; }
    let saved = sessions.find(s => s.session_id === row.session_id);
    if (!saved) { saved = { session_id: row.session_id, discovery: row.discovery, ...(row.review ? { review: row.review } : {}), ...(row.ended_at ? { ended_at: row.ended_at } : {}), resources: [] }; sessions.push(saved); }
    if (row.resource) saved.resources.push(historicalSummary(row.resource));
  }
  const has_more = offset + page.length < records.length;
  return { sessions, unsupported_files, has_more,
    ...(has_more ? { next_cursor: Buffer.from(JSON.stringify({ snapshot, offset: offset + page.length })).toString("base64url") } : {}) };
}
function historicalSummary(r: Resource) {
  return { id: r.id, name: r.name, location: r.location,
    ...(r.decision ? { decision: { action: r.decision.action, ...(r.decision.user_confirmation ? { user_confirmation: r.decision.user_confirmation } : {}) } } : {}),
    ...(r.result ? { result: { status: r.result.status } } : {}) };
}
export async function historicalResource(root: string, currentId: string, historicalId: string, resourceId: string) {
  sessionId(historicalId);
  if (historicalId === currentId) throw new SchemaError("use current status for this session");
  const saved = await getSession(root, historicalId);
  const row = saved.resources.find(r => r && r.id === resourceId);
  if (!row) throw new SchemaError("historical resource not found");
  return { historical: true, session_id: historicalId, resource: row, ...(saved.ended_at ? { ended_at: saved.ended_at } : {}) };
}
async function update<T>(root: string, id: string, fn: (session: Session) => T | Promise<T>) {
  const file = await sessionFile(root, id);
  await statePath(root, "sessions", id + ".json.lock");
  return withFileLock(file, async () => {
    const session = await getSession(root, id);
    const before = JSON.stringify(session);
    const result = await fn(session);
    if (JSON.stringify(session) !== before) await atomicWriteText(file, JSON.stringify(session, null, 2) + "\n");
    return result;
  });
}
function resource(session: Session, id: string) {
  const row = session.resources.find((r) => r.id === id);
  if (!row) throw new SchemaError("resource was not noted in this session");
  if (session.ended_at) throw new SchemaError("task is closed; use the returned next_session_id for new work");
  return row;
}
export async function noteResource(
  root: string,
  id: string,
  a: { name: string; location?: string; pid?: number; port?: number },
) {
  if (!a.name.trim()) throw new SchemaError("name is required");
  const pid = a.pid ?? (a.port !== undefined ? listeningPid(a.port) : undefined);
  const fact = pid === undefined ? undefined : processFact(pid);
  if (pid !== undefined && (!fact || fact.state.startsWith("Z")))
    throw new SchemaError("resource is not a live process");
  if (!fact && !a.location?.trim())
    throw new SchemaError("a non-process resource needs an exact location or native identity");
  for (;;) {
    id = await activeSession(root, id);
    const row = await update(root, id, (session) => {
      // Another request may close the task after resolution but before this lock.
      // Nothing has been registered or acted on yet: advance without rewriting history.
      if (session.ended_at) return undefined;
      const existing = session.resources.find((r) =>
        fact ? r.process && identityMatches(fact, r.process) : !r.process && r.location === a.location,
      );
      if (existing) return existing;
      const next: Resource = {
        id: randomUUID(),
        name: redactText(a.name.trim()),
        location: fact ? `process:${fact.pid}` : a.location!,
        ...(fact ? { process: fact } : {}),
      };
      session.resources.push(next);
      return next;
    });
    if (row) return { session_id: id, resource: row };
  }
}
export async function recordDecision(
  root: string,
  id: string,
  resourceId: string,
  decision: Decision,
  memoryName?: string,
) {
  if (!decision.basis.trim()) throw new SchemaError("explain the decision basis");
  if (decision.action === "keep" && !decision.user_confirmation?.trim())
    throw new SchemaError(
      "keep needs the user's explicit words asking to leave it after the task; quote current instruction or a confirmed memory note",
    );
  if (memoryName) {
    const note = await readMemory(root, memoryName);
    if (decision.action === "keep" && !note.markdown.includes(decision.user_confirmation!))
      throw new SchemaError("the quoted user confirmation is not in this memory note; read it and reconcile");
  }
  return update(root, id, (session) => {
    const row = resource(session, resourceId);
    const next: Decision = {
      action: decision.action,
      basis: redactText(decision.basis),
      ...(decision.user_confirmation ? { user_confirmation: redactText(decision.user_confirmation) } : {}),
    };
    if (row.decision && JSON.stringify(row.decision) !== JSON.stringify(next))
      row.decision_revisions = (row.decision_revisions ?? 0) + 1;
    row.decision = next;
    delete row.result;
    return row;
  });
}
function processState(expected: ProcessFact): "running" | "gone" | "changed" {
  const live = processFact(expected.pid);
  if (!live || live.state.startsWith("Z") || live.started_at !== expected.started_at) return "gone";
  return identityMatches(live, expected) ? "running" : "changed";
}
export async function reportCompletion(
  root: string,
  id: string,
  resourceId: string,
  status: "handled" | "unresolved",
  evidence: string,
  matchedExpectation?: boolean,
) {
  if (!evidence.trim()) throw new SchemaError("report current verification evidence");
  return update(root, id, (session) => {
    const row = resource(session, resourceId);
    if (status === "handled" && !row.decision) throw new SchemaError("record the decision first");
    if (status === "handled" && row.process && row.decision) {
      const state = processState(row.process);
      if (state === "changed" || (row.decision.action === "keep" ? state !== "running" : state === "running"))
        throw new SchemaError("live process state does not match the decision or its identity changed");
    }
    row.result = { status, evidence: redactText(evidence), at: new Date().toISOString(),
      ...(matchedExpectation !== undefined ? { matched_expectation: matchedExpectation } : {}) };
    return row;
  });
}
/** Mechanics only: remember which notes this task wrote, so closure can show it. */
export async function recordMemoryWrite(root: string, id: string, name: string) {
  noteName(name);
  return update(root, id, (session) => {
    if (session.ended_at) return;
    session.memory_writes = [...new Set([...(session.memory_writes ?? []), name])];
  });
}
export async function stopNoted(root: string, id: string, resourceId: string, grace = 5) {
  return update(root, id, (session) => {
    const row = resource(session, resourceId);
    if (!row.process) throw new SchemaError("use the project's native lifecycle for this resource");
    if (row.decision?.action !== "stop") throw new SchemaError("record an explicit stop decision before stopping");
    const state = processState(row.process);
    let evidence: string, handled: boolean;
    if (state !== "running") {
      evidence =
        state === "gone"
          ? "Original process is gone or replaced; no signal sent."
          : "Process identity changed within the same lifetime; no signal sent. Verify its native lifecycle.";
      handled = state === "gone";
    } else {
      const result = stopProcess(row.process.pid, grace, row.process);
      handled = result.gone;
      evidence = handled
        ? "Noted process and identified descendants stopped and verified gone."
        : "Some noted processes remain or their state is unresolved.";
    }
    row.result = { status: handled ? "handled" : "unresolved", evidence, at: new Date().toISOString() };
    return row;
  });
}
export async function recordTrashResult(root: string, id: string, resourceId: string, destination: string) {
  return update(root, id, (session) => {
    const row = resource(session, resourceId);
    row.result = {
      status: "handled",
      evidence: "Source moved to Trash and destination verified.",
      at: new Date().toISOString(),
      trash_destination: destination,
    };
    return row;
  });
}
function closedSummary(session: Session, id: string) {
  return {
    session_id: id,
    status: "closed",
    discovery: discoveryCoverage(session),
    ...(session.review ? { review: session.review } : {}),
    ...(session.learning ? { learning: session.learning } : {}),
    ...(session.next_session_id ? { next_session_id: session.next_session_id } : {}),
    resources: session.resources.map((r) => ({
      id: r.id,
      name: r.name,
      decision: r.decision?.action,
      result: r.result,
    })),
  };
}
export async function finishSession(root: string, id: string, review?: Review, learning?: Learning, guidanceNotes = 0): Promise<ReturnType<typeof closedSummary>> {
  if (review && (!review.summary.trim() || review.candidates_reconciled !== true || !Array.isArray(review.gaps) || review.gaps.some(gap => typeof gap !== "string" || !gap.trim())))
    throw new SchemaError("review needs checked scope/evidence, reconciled candidates and explicit coverage gaps");
  if (learning) {
    if (!Array.isArray(learning.memory_notes)) throw new SchemaError("learning.memory_notes must be a list of note filenames");
    if (!learning.memory_notes.length && !learning.no_note_reason?.trim())
      throw new SchemaError("learning needs memory_notes written or confirmed for this task, or a no_note_reason");
    for (const name of learning.memory_notes) {
      try { await readMemory(root, name); }
      catch (e: any) {
        if (e.code === "ENOENT") throw new SchemaError(`memory note ${name} does not exist; write it with uncamp_write_memory first`);
        throw e;
      }
    }
  }
  return update(root, id, (session) => {
    if (session.ended_at) return closedSummary(session, id);
    if (!session.resources.length && !review) return { session_id: id, status: "idle", discovery: "not_reported", resources: [] };
    const pending: string[] = [];
    for (const row of session.resources) {
      if (row.result?.status === "unresolved") {
        pending.push(`${row.name}: unresolved`);
        continue;
      }
      if (!row.decision) {
        pending.push(`${row.name}: decision missing`);
        continue;
      }
      if (row.process) {
        const state = processState(row.process),
          running = state === "running";
        if (state === "changed" || (row.decision.action === "keep" ? !running : running)) {
          pending.push(`${row.name}: process state does not match decision`);
          continue;
        }
        row.result ??= {
          status: "handled",
          evidence: running ? "Verified the kept process is still running." : "Verified original process is gone.",
          at: new Date().toISOString(),
        };
      } else if (row.result?.status !== "handled") pending.push(`${row.name}: completion evidence missing`);
    }
    if (pending.length)
      throw new SchemaError(
        `Session not closed: ${pending.join("; ")}. Resolve or report the blocker; do not claim completion.`,
      );
    const signals = learningSignals(session, guidanceNotes);
    // Agent-reported reviews also answer the learning question; internal standalone bookkeeping does not.
    if (review && !learning) throw new SchemaError(`Learning check required. ${learningPrompt(signals)}`);
    if (learning) {
      const written = session.memory_writes ?? [];
      session.learning = {
        memory_notes: [...new Set(learning.memory_notes)],
        written_this_task: learning.memory_notes.filter((n) => written.includes(n)),
        ...(learning.no_note_reason?.trim() ? { no_note_reason: redactText(learning.no_note_reason.trim()) } : {}),
        signals,
      };
    }
    if (review) session.review = { summary: redactText(review.summary), candidates_reconciled: true, gaps: review.gaps.map(gap => redactText(gap)) };
    session.ended_at = new Date().toISOString();
    session.next_session_id = randomUUID();
    return closedSummary(session, id);
  });
}
