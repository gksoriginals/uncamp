import type { Dirent } from "node:fs";
import { readFile, readdir, stat, unlink } from "node:fs/promises";
import { createHash, randomUUID } from "node:crypto";
import path from "node:path";
import { atomicWriteText, SchemaError, statePath, withFileLock, redactText } from "./core.js";
import { readMemory, noteName } from "./memory.js";
import { confirmRetired, fingerprint } from "./trash.js";

/**
 * Task state: this exact resource's decision for this task. Reusable guidance lives in resource memory;
 * the decision links to it (memory_name + memory_hash) or says why nothing is reusable.
 */
type Decision = {
  action: string;
  disposition: "act" | "keep" | "leave";
  basis: string;
  user_confirmation?: string;
  disk_retirement?: true;
  approved_path?: string;
  expected_fingerprint?: string;
  irreversible?: true;
  approved_identity?: string;
  user_approval?: string;
  memory_name?: string;
  memory_hash?: string;
  no_guidance_reason?: string;
};
export type DecisionInput = Omit<Decision, "memory_hash" | "irreversible" | "disk_retirement" | "disposition"> & {
  disposition?: Decision["disposition"];
  irreversible?: boolean;
  disk_retirement?: boolean;
};
export type Resource = {
  id: string;
  name: string;
  location: string;
  /** Other exact resources in this task that this resource monitors, belongs to, or depends on. */
  related_resource_ids?: string[];
  reassesses?: { session_id: string; resource_id: string }[];
  decision?: Decision;
  result?: { status: "handled" | "unresolved"; verification_method: string; evidence: string; at: string; retired_to?: string };
  pending_question?: { question: string; recommendation: string; reason: string; created_at: string };
};
export type Review = { summary: string; candidates_reconciled: true; gaps: string[] };
type Discovery = "partial" | "agent_reported" | "not_reported";
export function discoveryCoverage(session: { review?: Review }): Discovery {
  return session.review ? (session.review.gaps.length ? "partial" : "agent_reported") : "not_reported";
}
/** Memory notes this task read or wrote, with the hash seen: evidence that cited guidance was checked. */
type MemoryAccess = { name: string; hash: string; written?: true };
export type PriorActivityAck = { id: string; mtime_ms: number };
export type Session = { review?: Review; memory_notes?: string[]; memory_access?: MemoryAccess[]; prior_activity_seen?: PriorActivityAck[]; acknowledged_prior_activity?: PriorActivityAck[]; resources: Resource[]; ended_at?: string; next_session_id?: string };
export function pendingQuestions(session: Session) {
  return session.resources.flatMap((r) => r.pending_question ? [{ resource_id: r.id, name: r.name, location: r.location, ...r.pending_question }] : []);
}
/** Resources still missing a memory link or a reason nothing is reusable. */
export function missingGuidance(session: Session) {
  return session.resources.filter((r) => r.decision && !r.decision.memory_name && !r.decision.no_guidance_reason).map((r) => r.name);
}
export function memoryPrompt(missing: string[]) {
  return missing.length
    ? `Remember reusable handling before closure: for ${missing.join("; ")}, write or update the resource's note (situation, researched recommendation, conditions, how to verify) through the memory-writer skill (save_resource_guidance with resource_ids writes and links in one call), or link a note you read with link_resource_guidance, or give no_guidance_reason only for a genuine one-off (anything the project or its tasks create again, including images and fixtures, needs a note). Applies to every chosen action and resources left untouched.`
    : "Every decided resource links reusable guidance or a reason; finish with the review.";
}
export function sessionId(id?: string) {
  const value = id || process.env.CODEX_THREAD_ID || process.env.CURSOR_SESSION_ID || process.env.CLAUDE_CODE_SESSION_ID || process.env.CLAUDE_SESSION_ID;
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
export async function previousSessions(root: string, currentId: string, cursor?: string, limit = 20, compact = false) {
  if (!Number.isInteger(limit) || limit < 1 || limit > 100) throw new SchemaError("history_limit must be 1..100");
  const dir = await statePath(root, "sessions");
  let entries: Dirent[];
  try { entries = await readdir(dir, { withFileTypes: true }); }
  catch (e: any) { if (e.code === "ENOENT") entries = []; else throw e; }
  type Entry = { discovery?: Discovery; review?: Review; session_id: string; resource?: Resource; reassessed?: boolean; ended_at?: string; unsupported_file?: string };
  const records: Entry[] = [];
  const reassessed = new Set<string>();
  const acknowledged = new Map<string, number>();
  const current = await getSession(root, currentId);
  for (const link of current.resources.flatMap(r => r.reassesses ?? [])) reassessed.add(`${link.session_id}/${link.resource_id}`);
  let latestMs = -Infinity;
  let latestIso: string | null = null;
  if (current.ended_at && current.review) {
    const ms = Date.parse(current.ended_at);
    if (Number.isFinite(ms)) { latestMs = ms; latestIso = current.ended_at; }
  }
  const parsedSessions: ({ id: string; saved: Session } | { id: string; unsupported_file: string })[] = [];
  for (const entry of entries.sort((a, b) => a.name.localeCompare(b.name))) {
    if (!entry.name.endsWith(".json") || entry.name === currentId + ".json") continue;
    await statePath(root, "sessions", entry.name); // Redirected state fails closed even off-page.
    const id = entry.name.slice(0, -5);
    try {
      if (!entry.isFile() || !/^[a-zA-Z0-9_-]{1,120}$/.test(id)) throw new SchemaError("unsupported session file");
      const saved = await getSession(root, id);
      if (!saved.resources.every(r => r && typeof r.id === "string" && typeof r.name === "string" && typeof r.location === "string"))
        throw new SchemaError("unsupported session file");
      for (const link of saved.resources.flatMap(r => r.reassesses ?? [])) reassessed.add(`${link.session_id}/${link.resource_id}`);
      if (saved.ended_at && saved.review) {
        const ms = Date.parse(saved.ended_at);
        if (Number.isFinite(ms) && ms > latestMs) { latestMs = ms; latestIso = saved.ended_at; }
        for (const ack of saved.acknowledged_prior_activity ?? []) {
          if (ack && typeof ack.id === "string" && typeof ack.mtime_ms === "number" && Number.isFinite(ack.mtime_ms)) {
            acknowledged.set(ack.id, Math.max(acknowledged.get(ack.id) ?? -Infinity, ack.mtime_ms));
          }
        }
      }
      parsedSessions.push({ id, saved });
    } catch (e) {
      if (e instanceof SyntaxError || (e instanceof SchemaError && e.message.startsWith("unsupported session file")))
        parsedSessions.push({ id, unsupported_file: entry.name });
      else throw e;
    }
  }
  for (const item of parsedSessions) {
    if ("unsupported_file" in item) { records.push({ session_id: item.id, unsupported_file: item.unsupported_file }); continue; }
    const { id, saved } = item;
    const base = { session_id: id, discovery: discoveryCoverage(saved), ...(saved.review ? { review: saved.review } : {}), ...(saved.ended_at ? { ended_at: saved.ended_at } : {}) };
    // Memory-access-only bookkeeping (no resources, review or closure) is not task history.
    if (!saved.resources.length && !saved.review && !saved.ended_at) continue;
    if (!saved.resources.length) records.push(base);
    for (const r of saved.resources) records.push({ ...base, resource: r, reassessed: reassessed.has(`${id}/${r.id}`) });
  }
  // Fold only explicitly linked, identical settled observations. Never infer identity
  // from a reused location. The full snapshot still binds cursors and totals.
  const folded = new Set<Entry>();
  if (compact) {
    const candidates = new Map<string, Entry>();
    const referenced = new Set(records.flatMap(row =>
      (row.resource?.related_resource_ids ?? []).map(id => `${row.session_id}/${id}`)));
    for (const row of records) {
      const r = row.resource;
      if (row.ended_at && row.review?.gaps?.length === 0 && r?.decision?.disposition === "leave"
          && r.result?.status === "handled" && !r.pending_question && !r.related_resource_ids?.length
          && !referenced.has(`${row.session_id}/${r.id}`))
        candidates.set(`${row.session_id}/${r.id}`, row);
    }
    const content = ({ resource: r, review }: Entry) =>
      JSON.stringify([review, r?.name, r?.location, r?.decision, { ...r?.result, at: undefined }]);
    for (const row of candidates.values()) {
      for (const link of row.resource?.reassesses ?? []) {
        const prior = candidates.get(`${link.session_id}/${link.resource_id}`);
        if (prior && prior.ended_at! < row.ended_at! && content(prior) === content(row)) folded.add(prior);
      }
    }
  }
  const visible = compact ? records.filter(row => !folded.has(row)) : records;
  const snapshot = createHash("sha256").update(JSON.stringify([root, currentId, records, compact])).digest("hex");
  let offset = 0;
  if (cursor) {
    try {
      const parsed = JSON.parse(Buffer.from(cursor, "base64url").toString());
      if (parsed.snapshot !== snapshot) throw new Error();
      offset = parsed.offset;
      if (!Number.isSafeInteger(offset) || offset < 0 || offset >= visible.length) throw new Error();
    } catch { throw new SchemaError("history changed or invalid cursor; restart discovery"); }
  }
  const page = visible.slice(offset, offset + limit);
  const sessions: { discovery?: Discovery; review?: Review; session_id: string; ended_at?: string; resources: (ReturnType<typeof historicalSummary> & { reassessed?: boolean })[] }[] = [];
  const unsupported_files: string[] = [];
  for (const row of page) {
    if (row.unsupported_file) { unsupported_files.push(row.unsupported_file); continue; }
    let saved = sessions.find(s => s.session_id === row.session_id);
    if (!saved) { saved = { session_id: row.session_id, discovery: row.discovery, ...(row.review ? { review: row.review } : {}), ...(row.ended_at ? { ended_at: row.ended_at } : {}), resources: [] }; sessions.push(saved); }
    if (row.resource) saved.resources.push({ ...historicalSummary(row.resource), reassessed: row.reassessed === true });
  }
  const has_more = offset + page.length < visible.length;
  const waitingQuestions = page.flatMap(r => r.resource?.pending_question && !r.reassessed ? [{
    historical: true as const, session_id: r.session_id, resource_id: r.resource.id,
    name: r.resource.name, location: r.resource.location, ...r.resource.pending_question,
  }] : []);
  const totals = { resources: records.filter(r => r.resource).length,
    dispositions: { act: 0, keep: 0, leave: 0, undecided: 0 },
    results: { handled: 0, unresolved: 0, missing: 0 },
    waiting_on_user: records.filter(r => r.resource?.pending_question && !r.reassessed).length };
  for (const row of records) if (row.resource) {
    const disposition = row.resource.decision?.disposition;
    totals.dispositions[disposition ?? "undecided"]++;
    const status = row.resource.result?.status;
    totals.results[status ?? "missing"]++;
  }
  return { sessions, unsupported_files, has_more, totals, ...(compact ? { folded_observations: folded.size } : {}), pending_questions: waitingQuestions, last_reviewed_at: latestIso, acknowledged_activity: acknowledged,
    ...(has_more ? { next_cursor: Buffer.from(JSON.stringify({ snapshot, offset: offset + page.length })).toString("base64url") } : {}) };
}
function historicalSummary(r: Resource) {
  return { id: r.id, name: r.name, location: r.location,
    ...(r.related_resource_ids?.length ? { related_resource_ids: r.related_resource_ids } : {}),
    ...(r.decision ? { decision: { action: r.decision.action, disposition: r.decision.disposition, ...(r.decision.user_confirmation ? { user_confirmation: r.decision.user_confirmation } : {}) } } : {}),
    ...(r.result ? { result: { status: r.result.status, ...(r.result.retired_to ? { retired_to: r.result.retired_to } : {}) } } : {}),
    ...(r.reassesses?.length ? { reassesses: r.reassesses } : {}) };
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
type Observation = {
  basis: string;
  evidence: string;
  verification_method: string;
  memory_name?: string;
  no_guidance_reason?: string;
  historical_session_id?: string;
  historical_resource_id?: string;
};

export async function noteResource(
  root: string,
  id: string,
  a: { name: string; location: string; related_resource_ids?: string[]; observation?: Observation },
) {
  if (!a.name.trim()) throw new SchemaError("name is required");
  if (!a.location.trim()) throw new SchemaError("location is required: give the exact native identity of the resource");
  for (;;) {
    if (!a.observation) id = await activeSession(root, id);
    const row = await update(root, id, async (session) => {
      // Another request may close the task after resolution but before this lock.
      // Nothing has been registered or acted on yet: advance without rewriting history.
      if (session.ended_at && a.observation) throw new SchemaError("task is closed; verify again in the current task");
      if (session.ended_at) return undefined;
      const existing = session.resources.find((r) => r.location === a.location);
      const relatedIds = [...new Set(a.related_resource_ids ?? [])];
      if (existing && relatedIds.includes(existing.id)) throw new SchemaError("a resource cannot be related to itself");
      if (relatedIds.length && relatedIds.some((relatedId) => !session.resources.some((resource) => resource.id === relatedId)))
        throw new SchemaError("every related_resource_id must identify a resource already noted in this task");
      if (existing) {
        if (a.observation) throw new SchemaError("resource already noted; use its existing decision and verification workflow");
        if (relatedIds.length) existing.related_resource_ids = [...new Set([...(existing.related_resource_ids ?? []), ...relatedIds])];
        return existing;
      }
      const next: Resource = {
        id: randomUUID(),
        name: redactText(a.name.trim()),
        location: a.location,
        ...(relatedIds.length ? { related_resource_ids: relatedIds } : {}),
      };
      const obs = a.observation;
      if (obs) {
        const { historical_session_id: prior, historical_resource_id: ref } = obs;
        if (prior !== undefined || ref !== undefined) {
          if (!prior || !ref) throw new SchemaError("historical reassessment requires both IDs");
          next.reassesses = [await historicalLink(root, id, prior, ref)];
        }
        await applyDecision(root, session, next, {
          disposition: "leave", action: "Leave in place", basis: obs.basis,
          memory_name: obs.memory_name, no_guidance_reason: obs.no_guidance_reason,
        });
        await applyCompletion(next, "handled", obs.evidence, obs.verification_method);
      }
      session.resources.push(next);
      return next;
    });
    if (row) return { session_id: id, resource: row };
  }
}
/** Link a current-task resource to the immutable historical record it reassesses. */
export async function linkHistoricalReassessment(root: string, id: string, resourceId: string, historicalId: string, historicalResourceId: string) {
  const link = await historicalLink(root, id, historicalId, historicalResourceId);
  return update(root, id, (session) => {
    const row = resource(session, resourceId);
    row.reassesses ??= [];
    if (!row.reassesses.some(r => r.session_id === historicalId && r.resource_id === historicalResourceId)) row.reassesses.push(link);
    return row;
  });
}
async function historicalLink(root: string, id: string, historicalId: string, historicalResourceId: string) {
  sessionId(historicalId);
  if (historicalId === id) throw new SchemaError("a reassessment must refer to an earlier task");
  const saved = await getSession(root, historicalId);
  if (!saved.resources.some(r => r.id === historicalResourceId)) throw new SchemaError("historical resource not found");
  return { session_id: historicalId, resource_id: historicalResourceId };
}

export async function recordDecision(
  root: string,
  id: string,
  resourceId: string,
  decision: DecisionInput,
  memoryName?: string,
) {
  return update(root, id, session => applyDecision(root, session, resource(session, resourceId), decision, memoryName));
}

async function applyDecision(root: string, session: Session, row: Resource, decision: DecisionInput, memoryName?: string) {
  const disposition = decision.disposition ?? (decision.action.trim().toLowerCase() === "keep" ? "keep" : "act");
  if (!decision.basis.trim()) throw new SchemaError("explain the decision basis");
  if (!decision.action.trim()) throw new SchemaError("name the chosen native lifecycle action");
  if (disposition === "keep" && !decision.user_confirmation?.trim())
    throw new SchemaError(
      "keep needs the user's explicit words asking to leave it after the task; quote current instruction or a confirmed memory note",
    );
  if (disposition !== "keep" && decision.user_confirmation?.trim())
    throw new SchemaError("user_confirmation is only valid for an explicit keep");
  if (decision.irreversible && !decision.user_approval?.trim())
    throw new SchemaError("an irreversible native action needs a user-approval marker and exact identity");
  const name = memoryName ?? decision.memory_name;
  if (name && decision.no_guidance_reason?.trim())
    throw new SchemaError("cite a memory note or give no_guidance_reason, not both");
  let note: { hash: string; markdown: string } | undefined;
  if (name) {
    try { note = await readMemory(root, name); }
    catch (e: any) {
      if (e.code === "ENOENT") throw new SchemaError(`memory note ${name} does not exist; write it with save_resource_guidance first`);
      throw e;
    }
    if (disposition === "keep" && !note.markdown.includes(decision.user_confirmation!))
      throw new SchemaError("the quoted user confirmation is not in this memory note; read it and reconcile");
  }
  if (decision.disk_retirement) {
    if (disposition !== "act" || !decision.approved_path?.trim() || !path.isAbsolute(decision.approved_path) || !decision.expected_fingerprint || !decision.user_approval?.trim())
      throw new SchemaError("disk retirement needs an approval marker, the exact absolute path, and its measured fingerprint");
    if (path.resolve(decision.approved_path) !== path.resolve(row.location))
      throw new SchemaError("approved disk path does not match this resource's exact identity");
    const currentFingerprint = await fingerprint(row.location);
    if (currentFingerprint === "missing" || currentFingerprint !== decision.expected_fingerprint)
      throw new SchemaError("disk fingerprint changed; inspect the exact path again before deciding");
  }
  if (decision.irreversible && decision.approved_identity !== row.location)
    throw new SchemaError("irreversible-action approval must bind to this resource's exact identity");
  if (name && !(session.memory_access ?? []).some((m) => m.name === name && m.hash === note!.hash))
    throw new SchemaError(`read ${name} in this task (read_resource_guidance) and verify its conditions still apply before citing it`);
  const next: Decision = {
    action: redactText(decision.action.trim()),
    disposition,
    basis: redactText(decision.basis),
    ...(decision.user_confirmation ? { user_confirmation: redactText(decision.user_confirmation) } : {}),
    ...(decision.disk_retirement ? {
      disk_retirement: true as const,
      approved_path: decision.approved_path,
      expected_fingerprint: decision.expected_fingerprint,
      user_approval: redactText(decision.user_approval!),
    } : {}),
    ...(decision.irreversible ? {
      irreversible: true as const,
      approved_identity: decision.approved_identity,
      user_approval: redactText(decision.user_approval!),
    } : {}),
    ...(name ? { memory_name: name, memory_hash: note!.hash } : {}),
    ...(decision.no_guidance_reason?.trim() ? { no_guidance_reason: redactText(decision.no_guidance_reason.trim()) } : {}),
  };
  // Linking guidance after acting must not discard the verified result of the same decision.
  const same = (d?: Decision) => d && JSON.stringify([d.action, d.disposition, d.basis, d.user_confirmation, d.disk_retirement, d.approved_path, d.expected_fingerprint, d.irreversible, d.approved_identity, d.user_approval]);
  if (same(row.decision) !== same(next)) delete row.result;
  row.decision = next;
  delete row.pending_question;
  return row;
}
/** Link reusable guidance to an already decided resource without changing its decision or verified result. */
export async function linkMemory(root: string, id: string, resourceId: string, link: { memory_name?: string; no_guidance_reason?: string }) {
  const name = link.memory_name, reason = link.no_guidance_reason?.trim();
  if (!!name === !!reason) throw new SchemaError("give exactly one of memory_name or no_guidance_reason");
  let hash: string | undefined;
  if (name) {
    try { hash = (await readMemory(root, name)).hash; }
    catch (e: any) {
      if (e.code === "ENOENT") throw new SchemaError(`memory note ${name} does not exist; write it with save_resource_guidance first`);
      throw e;
    }
  }
  return update(root, id, (session) => {
    const row = resource(session, resourceId);
    if (!row.decision) throw new SchemaError("record the decision first");
    if (name && !(session.memory_access ?? []).some((m) => m.name === name && m.hash === hash))
      throw new SchemaError(`read ${name} in this task (read_resource_guidance) and verify its conditions still apply before citing it`);
    delete row.decision.memory_name; delete row.decision.memory_hash; delete row.decision.no_guidance_reason;
    if (name) Object.assign(row.decision, { memory_name: name, memory_hash: hash });
    else row.decision.no_guidance_reason = redactText(reason!);
    return row;
  });
}
export async function reportCompletion(
  root: string,
  id: string,
  resourceId: string,
  status: "handled" | "unresolved",
  evidence: string,
  verificationMethod = "Agent-reported native state verification",
  retiredTo?: string,
) {
  return update(root, id, session => applyCompletion(resource(session, resourceId), status, evidence, verificationMethod, retiredTo));
}

async function applyCompletion(row: Resource, status: "handled" | "unresolved", evidence: string, verificationMethod: string, retiredTo?: string) {
  if (!verificationMethod.trim()) throw new SchemaError("report how the current state was verified");
  if (!evidence.trim()) throw new SchemaError("report current verification evidence");
  if (status === "handled" && !row.decision) throw new SchemaError("record the decision first");
  let destination: string | undefined;
  if (status === "handled" && row.decision?.disk_retirement) {
    if (!retiredTo) throw new SchemaError("handled disk retirement requires retired_to");
    try {
      await confirmRetired(row.decision.approved_path!, retiredTo);
    } catch (error) {
      throw new SchemaError(error instanceof Error ? error.message : "disk retirement could not be verified");
    }
    destination = redactText(retiredTo);
  }
  row.result = { status, verification_method: redactText(verificationMethod), evidence: redactText(evidence),
    at: new Date().toISOString(), ...(destination ? { retired_to: destination } : {}) };
  return row;
}
export async function recordPendingQuestion(root: string, id: string, resourceId: string, question: string, recommendation: string, reason: string) {
  if (!question.trim() || !recommendation.trim() || !reason.trim()) throw new SchemaError("pending question needs a question, recommended action and reason");
  return update(root, id, (session) => {
    const row = resource(session, resourceId);
    if (row.decision || row.result?.status === "handled") throw new SchemaError("a pending user question is for an undecided or unresolved resource; reconcile an existing decision or handled result");
    row.pending_question = { question: redactText(question.trim()), recommendation: redactText(recommendation.trim()), reason: redactText(reason.trim()), created_at: new Date().toISOString() };
    return row;
  });
}
/** Mechanics only: remember which note versions this task read or wrote. */
export async function recordMemoryAccess(root: string, id: string, name: string, hash: string, written = false) {
  noteName(name);
  return update(root, id, (session) => {
    if (session.ended_at) return;
    const access = (session.memory_access ?? []).filter((m) => !(m.name === name && m.hash === hash));
    const prior = (session.memory_access ?? []).find((m) => m.name === name && m.hash === hash);
    access.push({ name, hash, ...(written || prior?.written ? { written: true as const } : {}) });
    session.memory_access = access;
  });
}
function closedSummary(session: Session, id: string) {
  return {
    session_id: id,
    status: "closed",
    discovery: discoveryCoverage(session),
    ...(session.review ? { review: session.review } : {}),
    ...(session.memory_notes ? { memory_notes: session.memory_notes } : {}),
    ...(session.next_session_id ? { next_session_id: session.next_session_id } : {}),
    resources: session.resources.map((r) => ({
      id: r.id,
      name: r.name,
      decision: r.decision?.action,
      ...(r.decision?.memory_name ? { memory_name: r.decision.memory_name } : {}),
      ...(r.decision?.no_guidance_reason ? { no_guidance_reason: r.decision.no_guidance_reason } : {}),
      ...(r.reassesses?.length ? { reassesses: r.reassesses } : {}),
      result: r.result,
      ...(r.pending_question ? { pending_question: r.pending_question } : {}),
    })),
  };
}
export async function finishSession(root: string, id: string, review?: Review, memoryNotes?: string[]): Promise<ReturnType<typeof closedSummary>> {
  if (review && (!review.summary.trim() || review.candidates_reconciled !== true || !Array.isArray(review.gaps) || review.gaps.some(gap => typeof gap !== "string" || !gap.trim())))
    throw new SchemaError("review needs checked scope/evidence, reconciled candidates and explicit coverage gaps");
  for (const name of memoryNotes ?? []) {
    try { await readMemory(root, name); }
    catch (e: any) {
      if (e.code === "ENOENT") throw new SchemaError(`memory note ${name} does not exist; write it with save_resource_guidance first`);
      throw e;
    }
  }
  const summary = await update(root, id, (session) => {
    if (session.ended_at) return closedSummary(session, id);
    if (!session.resources.length && !review) return { session_id: id, status: "idle", discovery: "not_reported" as const, resources: [] };
    const pending: string[] = [];
    for (const row of session.resources) {
      if (row.pending_question) continue;
      if (row.result?.status === "unresolved") {
        pending.push(`${row.name}: unresolved`);
        continue;
      }
      if (!row.decision) {
        pending.push(`${row.name}: decision missing`);
        continue;
      }
      if (row.result?.status !== "handled") pending.push(`${row.name}: completion evidence missing`);
    }
    if (pending.length) throw new SchemaError(`Session not closed: ${pending.join("; ")}. Resolve or record a pending user question; do not claim completion.`);
    // Agent-reported task closure also remembers reusable handling.
    const missing = missingGuidance(session);
    if (review && missing.length) throw new SchemaError(`Session not closed: memory link missing. ${memoryPrompt(missing)}`);
    if (memoryNotes?.length) session.memory_notes = [...new Set(memoryNotes)];
    if (review) {
      session.review = { summary: redactText(review.summary), candidates_reconciled: true, gaps: review.gaps.map(gap => redactText(gap)) };
      if (session.prior_activity_seen?.length) session.acknowledged_prior_activity = session.prior_activity_seen;
    }
    delete session.prior_activity_seen;
    session.ended_at = new Date().toISOString();
    session.next_session_id = randomUUID();
    return closedSummary(session, id);
  });
  if (summary.status === "closed") {
    try { await unlink(await statePath(root, "sessions", sessionId(id) + ".activity.jsonl")); } catch { /* scratch file is optional */ }
    const dir = await statePath(root, "sessions");
    try {
      for (const entry of await readdir(dir, { withFileTypes: true })) {
        if (!entry.name.endsWith(".activity.jsonl") || !entry.isFile()) continue;
        const otherId = entry.name.slice(0, -".activity.jsonl".length);
        if (!/^[a-zA-Z0-9_-]{1,120}$/.test(otherId)) continue;
        try {
          const other = await getSession(root, otherId);
          // Only delete activity files whose owning session is explicitly closed; never delete an unclosed session's breadcrumbs.
          if (other.ended_at) await unlink(await statePath(root, "sessions", entry.name));
        } catch { /* ignore unsupported or vanished session files */ }
      }
    } catch { /* best-effort cleanup */ }
  }
  return summary;
}

/** Latest closed review timestamp for this project, used strictly as a discovery hint. */
export async function lastReviewedAt(root: string): Promise<string | null> {
  const dir = await statePath(root, "sessions");
  let entries: Dirent[];
  try { entries = await readdir(dir, { withFileTypes: true }); }
  catch (e: any) { if (e.code === "ENOENT") return null; throw e; }
  let latestMs = -Infinity;
  let latestIso: string | null = null;
  for (const entry of entries) {
    if (!entry.name.endsWith(".json")) continue;
    await statePath(root, "sessions", entry.name);
    const id = entry.name.slice(0, -5);
    if (!entry.isFile() || !/^[a-zA-Z0-9_-]{1,120}$/.test(id)) continue;
    try {
      const saved = await getSession(root, id);
      if (!saved.ended_at || !saved.review) continue;
      const ms = Date.parse(saved.ended_at);
      if (Number.isFinite(ms) && ms > latestMs) {
        latestMs = ms;
        latestIso = saved.ended_at;
      }
    } catch { /* ignore unsupported or malformed session files */ }
  }
  return latestIso;
}

export type TaskActivitySummary = {
  total_events: number;
  truncated?: true;
  omitted_items?: number;
  items: {
    tool: string;
    background: boolean;
    command_head?: string;
    count: number;
    last_at: string;
    job_ids?: string[];
    exit_codes?: number[];
  }[];
};

function sanitizeCommandHead(raw: string): string | undefined {
  const line = raw.split(/[\r\n]/, 1)[0]?.trim();
  if (!line) return undefined;
  for (const tok of line.split(/\s+/)) {
    if (/^[A-Za-z_][A-Za-z0-9_]*=/.test(tok)) continue;
    const base = path.basename(tok.replace(/^['"]|['"]$/g, ""));
    return /^[a-zA-Z0-9_.-]{1,40}$/.test(base) && !base.startsWith("-") ? base : undefined;
  }
  return undefined;
}

/** Read and deduplicate optional PostToolUse activity breadcrumbs for the active task. */
export async function readTaskActivity(root: string, id: string): Promise<TaskActivitySummary | undefined> {
  const file = await statePath(root, "sessions", sessionId(id) + ".activity.jsonl");
  let raw: string;
  try { raw = await readFile(file, "utf8"); }
  catch (e: any) { if (e.code === "ENOENT") return undefined; throw e; }
  type Agg = TaskActivitySummary["items"][number] & { _jobs: Set<string>; _codes: Set<number> };
  const map = new Map<string, Agg>();
  let total = 0;
  let truncated = false;
  for (const line of raw.split("\n")) {
    const trimmed = line.trim();
    if (!trimmed) continue;
    let parsed: any;
    try { parsed = JSON.parse(trimmed); } catch { continue; }
    if (parsed?._truncated === true) { truncated = true; continue; }
    if (!parsed || typeof parsed.tool !== "string" || typeof parsed.at !== "string") continue;
    total++;
    const background = Boolean(parsed.background);
    const rawHead = typeof parsed.command_head === "string" ? parsed.command_head : typeof parsed.command === "string" ? parsed.command : undefined;
    const head = rawHead ? sanitizeCommandHead(rawHead) : undefined;
    const key = JSON.stringify([parsed.tool, background, head ?? ""]);
    let agg = map.get(key);
    if (!agg) {
      agg = { tool: parsed.tool, background, ...(head ? { command_head: head } : {}), count: 0, last_at: parsed.at, _jobs: new Set(), _codes: new Set() };
      map.set(key, agg);
    }
    agg.count++;
    if (parsed.at > agg.last_at) agg.last_at = parsed.at;
    if (typeof parsed.job_id === "string" && parsed.job_id) agg._jobs.add(parsed.job_id);
    if (typeof parsed.exit_code === "number" && Number.isInteger(parsed.exit_code)) agg._codes.add(parsed.exit_code);
  }
  if (!total && !truncated) return undefined;
  const all = [...map.values()];
  const omitted = Math.max(0, all.length - 30);
  if (omitted > 0) truncated = true;
  const items = all
    .slice(-30)
    .map(({ _jobs, _codes, ...rest }) => {
      if (_jobs.size > 10) truncated = true;
      return {
        ...rest,
        ...(_jobs.size ? { job_ids: [..._jobs].slice(-10) } : {}),
        ...(_codes.size ? { exit_codes: [..._codes] } : {}),
      };
    });
  return {
    total_events: total,
    ...(truncated ? { truncated: true as const } : {}),
    ...(omitted > 0 ? { omitted_items: omitted } : {}),
    items,
  };
}

const MAX_PRIOR_ACTIVITY_SESSIONS = 5;

/** Surface unclosed prior breadcrumbs not yet acknowledged at their current mtime (bounded to 5 most recent) without deleting unclosed files. */
export async function unclosedTaskActivity(root: string, currentId: string, acknowledged = new Map<string, number>()): Promise<{
  sessions: (TaskActivitySummary & { session_id: string })[];
  seen: PriorActivityAck[];
  truncated?: true;
  omitted_sessions?: number;
}> {
  const dir = await statePath(root, "sessions");
  let entries: Dirent[];
  try { entries = await readdir(dir, { withFileTypes: true }); }
  catch (e: any) { if (e.code === "ENOENT") return { sessions: [], seen: [] }; throw e; }
  const candidates: { id: string; mtime_ms: number }[] = [];
  for (const entry of entries.sort((a, b) => a.name.localeCompare(b.name))) {
    if (!entry.name.endsWith(".activity.jsonl")) continue;
    const filePath = await statePath(root, "sessions", entry.name);
    const id = entry.name.slice(0, -".activity.jsonl".length);
    if (id === currentId || !entry.isFile() || !/^[a-zA-Z0-9_-]{1,120}$/.test(id)) continue;
    try {
      const saved = await getSession(root, id);
      if (saved.ended_at) continue;
    } catch { /* unclosed or missing session json */ }
    try {
      const st = await stat(filePath);
      if (st.size > 0 && (acknowledged.get(id) ?? -Infinity) < st.mtimeMs) candidates.push({ id, mtime_ms: st.mtimeMs });
    } catch { /* vanished */ }
  }
  candidates.sort((a, b) => a.mtime_ms - b.mtime_ms || a.id.localeCompare(b.id));
  const omitted = Math.max(0, candidates.length - MAX_PRIOR_ACTIVITY_SESSIONS);
  const top = candidates.slice(-MAX_PRIOR_ACTIVITY_SESSIONS);
  const sessions: (TaskActivitySummary & { session_id: string })[] = [];
  const seen: PriorActivityAck[] = [];
  for (const c of top) {
    const summary = await readTaskActivity(root, c.id);
    if (summary) {
      sessions.push({ session_id: c.id, ...summary });
      seen.push({ id: c.id, mtime_ms: c.mtime_ms });
    }
  }
  return { sessions, seen, ...(omitted > 0 ? { truncated: true as const, omitted_sessions: omitted } : {}) };
}

/** Remember which unclosed prior activity files were surfaced to this review so closure can acknowledge only those IDs. */
export async function recordPriorActivitySeen(root: string, id: string, seen: PriorActivityAck[]) {
  if (!seen.length) return;
  await update(root, id, (session) => {
    if (session.ended_at) return;
    const merged = new Map((session.prior_activity_seen ?? []).map((s) => [s.id, s.mtime_ms]));
    for (const s of seen) merged.set(s.id, Math.max(merged.get(s.id) ?? -Infinity, s.mtime_ms));
    session.prior_activity_seen = [...merged.entries()].map(([sid, mtime_ms]) => ({ id: sid, mtime_ms }));
  });
}
