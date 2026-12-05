import { readFile, readdir } from "node:fs/promises";
import { randomUUID } from "node:crypto";
import { atomicWriteText, SchemaError, statePath, withFileLock, redactText } from "./core.js";
import { processFact, identityMatches, stopProcess, listeningPid, type ProcessFact } from "./workloads.js";
import { listMemory, readMemory } from "./memory.js";

type Decision = { action: "stop" | "keep" | "handle"; basis: string; user_confirmation?: string };
export type Resource = {
  id: string;
  name: string;
  location: string;
  process?: ProcessFact;
  decision?: Decision;
  result?: { status: "handled" | "unresolved"; evidence: string; at: string; trash_destination?: string };
};
export type Session = { resources: Resource[]; ended_at?: string };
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
/** Historical discovery only: never mutate another task or infer a current lifecycle. */
export async function previousSessions(root: string, currentId: string) {
  const dir = await statePath(root, "sessions");
  let entries;
  try {
    entries = await readdir(dir, { withFileTypes: true });
  } catch (e: any) {
    if (e.code === "ENOENT") return { sessions: [], unsupported_files: [] };
    throw e;
  }
  const sessions: ({ session_id: string } & Session)[] = [],
    unsupported_files: string[] = [];
  for (const entry of entries.sort((a, b) => a.name.localeCompare(b.name))) {
    if (!entry.name.endsWith(".json") || entry.name === currentId + ".json") continue;
    // Validate even non-files: redirected state must fail closed, not be followed.
    await statePath(root, "sessions", entry.name);
    const id = entry.name.slice(0, -5);
    if (!entry.isFile() || !/^[a-zA-Z0-9_-]{1,120}$/.test(id)) {
      unsupported_files.push(entry.name);
      continue;
    }
    try {
      const session = await getSession(root, id);
      if (!session.resources.every(r =>
        r && typeof r.id === "string" && typeof r.name === "string" && typeof r.location === "string",
      )) {
        unsupported_files.push(entry.name);
        continue;
      }
      sessions.push({
        session_id: id,
        resources: session.resources,
        ...(session.ended_at ? { ended_at: session.ended_at } : {}),
      });
    } catch (e) {
      if (e instanceof SyntaxError || (e instanceof SchemaError && e.message.startsWith("unsupported session file")))
        unsupported_files.push(entry.name);
      else throw e;
    }
  }
  return { sessions, unsupported_files };
}
async function update<T>(root: string, id: string, fn: (session: Session) => T | Promise<T>) {
  const file = await sessionFile(root, id);
  await statePath(root, "sessions", id + ".json.lock");
  return withFileLock(file, async () => {
    const session = await getSession(root, id),
      result = await fn(session);
    await atomicWriteText(file, JSON.stringify(session, null, 2) + "\n");
    return result;
  });
}
function resource(session: Session, id: string) {
  const row = session.resources.find((r) => r.id === id);
  if (!row) throw new SchemaError("resource was not noted in this session");
  if (session.ended_at) throw new SchemaError("session is closed; note a new resource to reopen it");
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
  const row = await update(root, id, (session) => {
    // A completed task is not a perpetual obligation to keep its old processes alive.
    // Only a successfully closed session can be replaced; unresolved tasks retain all resources.
    if (session.ended_at) {
      session.resources = [];
      delete session.ended_at;
    }
    const existing = session.resources.find((r) =>
      fact ? r.process && identityMatches(fact, r.process) : !r.process && r.location === a.location,
    );
    if (existing && !session.ended_at) return existing;
    const next: Resource = {
      id: randomUUID(),
      name: redactText(a.name.trim()),
      location: fact ? `process:${fact.pid}` : a.location!,
      ...(fact ? { process: fact } : {}),
    };
    session.resources.push(next);
    return next;
  });
  return {
    session_id: id,
    resource: row,
    memory: await listMemory(root),
    next: "Identity noted. Leave the decision pending and continue the task. Before the final answer, review task context and project leftovers with uncamp_get_status (include_previous_sessions: true), refresh the catalogue with uncamp_list_memory, read relevant notes and decide. Investigate earlier when the task or safety requires it. No note match is assumed.",
  };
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
    row.decision = {
      action: decision.action,
      basis: redactText(decision.basis),
      ...(decision.user_confirmation ? { user_confirmation: redactText(decision.user_confirmation) } : {}),
    };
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
    row.result = { status, evidence: redactText(evidence), at: new Date().toISOString() };
    return row;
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
    resources: session.resources.map((r) => ({
      id: r.id,
      name: r.name,
      decision: r.decision?.action,
      result: r.result,
    })),
  };
}
export async function finishSession(root: string, id: string) {
  return update(root, id, (session) => {
    if (session.ended_at) return closedSummary(session, id);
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
    session.ended_at = new Date().toISOString();
    return closedSummary(session, id);
  });
}
