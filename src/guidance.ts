import { mkdir, readFile, writeFile, access } from "node:fs/promises";
import path from "node:path";
import { createHash, randomUUID } from "node:crypto";
import { configuredProject } from "./projectRoot.js";
import { currentItems, readEvents, writeEventsMarkdown } from "./memory.js";
import { SchemaError } from "./core.js";
import { commandHash } from "./workloads.js";
import { readSession, getSession, decideWorkload } from "./session.js";
import { moveMemoryNoteToTrash } from "./trash.js";

export async function getProjectGuidance(projectPath: string, itemIds?: string[], prefix?: string) {
  const { root, entry, memory } = await configuredProject(projectPath);
  let rows = await currentItems(await readEvents(memory), root);
  if (prefix) {
    const p = path.resolve(root, prefix);
    rows = rows.filter((r) => r.location === p || r.location.startsWith(p + path.sep));
  }
  if (itemIds === undefined)
    return {
      project_id: entry.id,
      project_path: root,
      count: rows.length,
      catalogue: rows.map((r) => ({
        id: r.id,
        name: r.name,
        kind: r.kind,
        location: r.location,
        event_id: r.event_id,
        situations: r.recommendations.map((x: any) => x.situation),
      })),
      items: [],
      missing: [],
    };
  const map = new Map(rows.map((r) => [r.id, r]));
  return {
    project_id: entry.id,
    project_path: root,
    count: itemIds.filter((i) => map.has(i)).length,
    catalogue: [],
    items: itemIds.flatMap((i) => (map.has(i) ? [map.get(i)] : [])),
    missing: itemIds.filter((i) => !map.has(i)),
  };
}
export async function recordProjectGuidance(a: any) {
  const { root, entry, memory } = await configuredProject(a.project_path);
  const rows = await currentItems(await readEvents(memory), root),
    prev = rows.find((r) => r.id === a.item.id);
  if (prev && a.base_event_id !== prev.event_id)
    throw new SchemaError(
      "guidance changed since it was read; retrieve the latest item and reconcile before recording",
    );
  if (!prev && a.base_event_id) throw new SchemaError("base_event_id does not identify a current item");
  if (prev && a.item.location !== prev.location)
    throw new SchemaError(
      "an item's location cannot change through guidance update; record and review identity explicitly",
    );
  const e = {
    schema_version: 2,
    event_id: `guidance-${randomUUID()}`,
    event_type: "item_instruction",
    what: { id: a.item.id, name: a.item.name, kind: a.item.kind, location: a.item.location },
    recommendations: a.recommendations,
    claim: a.claim,
    agent: { harness: a.agent, session_id: a.session_id },
    project: { id: entry.id, consumers: [] },
    created: { at: new Date().toISOString(), source: a.claim === "verified" ? "discovered" : a.claim },
    correction_of: a.base_event_id ?? null,
  };
  await writeEventsMarkdown(memory, [e]);
  return {
    ok: true,
    project_id: entry.id,
    item_id: a.item.id,
    event_id: e.event_id,
    revision_of: a.base_event_id ?? null,
  };
}
const identityFile = (root: string) => path.join(root, ".uncamp", "resource-identities.json");
async function identities(root: string) {
  try {
    return JSON.parse(await readFile(identityFile(root), "utf8"));
  } catch {
    return {};
  }
}
async function writeIdentity(root: string, id: string, value: any) {
  const data = await identities(root);
  data[id] = { ...(data[id] ?? {}), ...value };
  await mkdir(path.dirname(identityFile(root)), { recursive: true });
  await writeFile(identityFile(root), JSON.stringify(data, null, 2) + "\n");
}
const slug = (s: string) =>
  s
    .toLowerCase()
    .replace(/[^a-z0-9]+/g, "-")
    .replace(/^-|-$/g, "")
    .slice(0, 60) || "resource";
export const userConfirmed = (sources: any[] | undefined) =>
  !!sources?.some((s) => typeof s === "string" && s.trim().toLowerCase().startsWith("user:"));
function confirmed(sources: any[]) {
  return userConfirmed(sources);
}
export function entryDecision(item: any) {
  let decision: null | string = null,
    user = false;
  for (const r of item.recommendations ?? []) {
    const t = String(r.recommendation || "")
      .trim()
      .toLowerCase();
    if (t.startsWith("stop:") || t === "stop") decision = "stop";
    if (t.startsWith("keep:") || t === "keep") decision = "keep";
    user ||= confirmed(r.sources || []);
  }
  return [decision, user] as const;
}
export function noteIdentity(n: any) {
  const ports = new Set<number>(n.ports ?? []);
  if (Number.isFinite(n.pid)) for (const p of workloadsApi.listeningPorts(Number(n.pid))) ports.add(p);
  const kind = slug(n.kind || ""),
    parts = String(n.command || "")
      .trim()
      .split(/\s+/),
    partialExecutableOnly = parts.length === 2 && parts[1]!.startsWith("/");
  return {
    ports: [...ports].sort((a: number, b: number) => a - b),
    kind: ["process", "resource", "workload", "server"].includes(kind) ? null : kind,
    command: partialExecutableOnly ? null : commandHash(n.command),
  };
}
export async function savedMemory(root: string, note: any, workloads: any[] = []) {
  const events = await readEvents(path.join(root, ".uncamp", "memory"));
  const rows = await currentItems(events, root);
  const ids = await identities(root),
    now = noteIdentity(note),
    ambiguous = now.kind && workloads.some((x) => x.pid !== note.pid && noteIdentity(x).kind === now.kind),
    ports = new Set(note.ports ?? []);
  return rows
    .filter((r) => r.id.startsWith("resource:"))
    .flatMap((r) => {
      const i = ids[r.id] ?? {};
      if (
        !(now.command && i.command && i.command === now.command) &&
        !(now.kind && i.kind === now.kind && !ambiguous) &&
        ![...(i.ports ?? [])].some((p: number) => ports.has(p))
      )
        return [];
      let [decision, user] = entryDecision(r);
      decision ??= i.decision ?? null;
      const date = String(events.find((e) => e.event_id === r.event_id)?.created?.at || "").slice(0, 10);
      const text = String(r.recommendations[0]?.recommendation || "")
        .replace(/\s+/g, " ")
        .slice(0, 200);
      const message =
        decision && user
          ? `Saved memory: user confirmed ${decision} for this resource on ${date}; follow it unless the user says otherwise. Pass memory_event_id=${r.event_id} to uncamp_record_resource_decision.`
          : `Saved memory: ${user ? "user confirmed" : "an earlier session recorded"} this guidance for this resource on ${date}: "${text}". ${user ? "Follow it unless the user says otherwise. " : "Check it before relying on it. "}memory_event_id=${r.event_id}.`;
      return [
        {
          memory_event_id: r.event_id,
          item_id: r.id,
          resource: r.name,
          decision,
          user_confirmed: user,
          date,
          text,
          message,
        },
      ];
    });
}
export async function savedMemoryForPid(root: string, pid: number, sid?: string) {
  const s = await getSession(root, sid);
  const n = [...s.workloads].reverse().find((r: any) => r.pid === pid);
  return n ? savedMemory(root, n, s.workloads) : [];
}
export async function recordResourceDecision(a: any) {
  if (!["stop", "keep"].includes(a.decision)) throw new SchemaError("decision must be 'stop' or 'keep'");
  const { root, memory } = await configuredProject(a.project_path);
  const s = await getSession(root, a.session_id),
    note = s.workloads.find((r: any) => r.pid === a.pid);
  if (!note)
    throw new SchemaError(`resource ${a.pid} was not noted in this session; note it with uncamp_note_workload first`);
  const saved = await savedMemory(root, note, s.workloads),
    same = saved.find((x) => x.user_confirmed && x.decision === a.decision),
    conflict = saved.find((x) => x.user_confirmed && x.decision && x.decision !== a.decision),
    sources = a.sources ?? [];
  if (a.decision === "keep" && !a.memory_event_id && !confirmed(sources) && !same)
    throw new SchemaError(
      "a keep needs the user's own words as a source starting with 'user:'; if the user has not clearly asked to leave it running after the task, ask them before recording a keep; otherwise the decision is 'stop'",
    );
  if (conflict && !confirmed(sources))
    throw new SchemaError(
      `Not recorded: saved memory for this resource (${conflict.resource}, ${conflict.date}) says the user confirmed ${conflict.decision}, and this call says ${a.decision} without new words from the user. Follow the saved memory (call again with memory_event_id=${conflict.memory_event_id}). If the user has just told you otherwise, record their new words as a 'user:' source; that corrects the saved entry.`,
    );
  let itemId: string, eventId: string;
  const selected = a.memory_event_id ? saved.find((x) => x.memory_event_id === a.memory_event_id) : same;
  if (a.memory_event_id) {
    const event = (await readEvents(memory)).find((e) => e.event_id === a.memory_event_id);
    if (!event) throw new SchemaError(`memory_event_id ${a.memory_event_id} is not in this project's memory`);
    const userSource = (event.recommendations ?? [])
      .flatMap((r: any) => r.sources ?? [])
      .some((s: string) => s.trim().toLowerCase().startsWith("user:"));
    if (a.decision === "keep" && !userSource)
      throw new SchemaError(
        "a keep needs a memory entry the user confirmed (a source starting with 'user:'); ask the user or record the decision with their words as a 'user:' source",
      );
    itemId = event.what.id;
    eventId = a.memory_event_id;
  } else if (selected && !confirmed(sources)) {
    itemId = selected.item_id;
    eventId = selected.memory_event_id;
  } else {
    if (!a.resource?.trim() || !a.reason?.trim())
      throw new SchemaError("pass resource (what it is) and reason (why this decision), or memory_event_id");
    if (!sources.length)
      throw new SchemaError("pass at least one source: the user's words ('user: ...') or what you inspected");
    itemId = saved[0]?.item_id ?? `resource:${slug(a.resource)}`;
    const current = (await currentItems(await readEvents(memory), root)).find((x) => x.id === itemId);
    const rr = await recordProjectGuidance({
      project_path: root,
      item: { id: itemId, name: saved[0]?.resource ?? a.resource, kind: "runtime resource", location: root },
      recommendations: [
        {
          situation: `When ${a.resource} is started in this project and the task is finished`,
          recommendation: `${a.decision}: ${a.reason}`,
          scope: "this project",
          conditions: [],
          rechecks: ["the process is the one this session started"],
          evidence: a.reason,
          sources,
        },
      ],
      claim: "observed",
      agent: a.agent || "unknown",
      session_id: s.session_id,
      base_event_id: current?.event_id,
    });
    eventId = rr.event_id;
  }
  const workloads = await decideWorkload(root, a.pid, a.decision, eventId, s.session_id);
  await writeIdentity(root, itemId, { ...noteIdentity(note), decision: a.decision });
  const undecided = workloads.filter((x: any) => !x.decision).map((x: any) => x.pid);
  return {
    ok: true,
    session_id: s.session_id,
    pid: a.pid,
    decision: a.decision,
    event_id: eventId,
    undecided,
    saved_memory: saved,
    detail: `Recorded.${same && !confirmed(sources) ? " Followed the saved memory." : ""} ${a.decision === "stop" ? "Stop it before your final answer." : "Leave it running and tell the user."}${undecided.length ? ` Still undecided: ${undecided.join(", ")}.` : ""}`,
  };
}
export async function recordProjectOutcome(a: any) {
  const { root, entry, memory } = await configuredProject(a.project_path);
  if (!a.summary?.trim()) throw new SchemaError("summary must say what happened");
  if (!a.evidence?.length)
    throw new SchemaError("evidence must list at least one thing you checked, such as a command and its result");
  const what = { ...a.item };
  const cleanup: any = {
    outcome: a.outcome,
    operation_id:
      a.operation_id ||
      `op-${createHash("sha256").update(`${a.item.id}\0${a.outcome}\0${a.session_id}`).digest("hex").slice(0, 16)}`,
  };
  if (a.outcome === "moved") {
    if (!a.trash_destination)
      throw new SchemaError("a moved outcome needs trash_destination, the path the item now has in the Trash");
    try {
      await access(what.location);
      throw new SchemaError(`${what.location} still exists; record a moved outcome after the move`);
    } catch (e: any) {
      if (e instanceof SchemaError) throw e;
    }
    try {
      await access(a.trash_destination);
    } catch {
      throw new SchemaError(`trash_destination ${a.trash_destination} does not exist`);
    }
    cleanup.trash_destination = a.trash_destination;
  }
  if (["stopped", "stopped_default", "restarted"].includes(a.outcome)) {
    const s = await getSession(root, a.session_id),
      n = s.workloads.find((x: any) => x.pid === a.workload_pid);
    if (!n)
      throw new SchemaError(
        `workload ${a.workload_pid} was not noted in this session; note it with uncamp_note_workload when the process starts`,
      );
    if (processHasIdentity(n))
      throw new SchemaError(
        `process ${n.pid} started ${n.started_at} is still running; record the outcome after it has stopped`,
      );
    what.location = `runtime://process/${n.pid}`;
    const executable =
      String(n.command || "")
        .split(/\s+/)
        .find((part: string) => part.startsWith("/")) || "/unknown";
    what.runtime_identity = { kind: "process", id: String(n.pid), started_at: n.started_at, executable };
    cleanup.runtime_identity = what.runtime_identity;
    delete what.bytes;
  }
  const op = cleanup.operation_id,
    eventId =
      "mcp-outcome-" + createHash("sha256").update(`${entry.id}\0${a.item.id}\0${op}`).digest("hex").slice(0, 24);
  const events = await readEvents(memory),
    old = events.find((x) => x.event_id === eventId);
  if (old)
    return {
      ok: true,
      already_recorded: true,
      project_id: entry.id,
      item_id: a.item.id,
      event_id: eventId,
      location: old.what.location,
    };
  const event = {
    schema_version: 1,
    event_id: eventId,
    event_type: "cleanup_outcome",
    what,
    action: a.outcome,
    why: a.summary,
    cleanup,
    claim: "verified",
    agent: { harness: a.agent, session_id: a.session_id },
    project: { id: entry.id, consumers: [] },
    created: { at: new Date().toISOString(), source: "observed" },
    can_go_when: a.can_go_when || "Nothing pending; this records a completed outcome.",
    evidence_ids: a.evidence,
    correction_of: null,
  };
  await writeEventsMarkdown(memory, [event]);
  return {
    ok: true,
    already_recorded: false,
    project_id: entry.id,
    item_id: a.item.id,
    event_id: eventId,
    location: what.location,
  };
}
function processHasIdentity(n: any) {
  return awaitableFact(n.pid, n);
}
function awaitableFact(pid: number, n: any) {
  const { processFact, identityMatches } = requireWorkloads();
  const live = processFact(pid);
  return !!live && identityMatches(live, n);
}
function requireWorkloads() {
  return workloadsApi;
}
import * as workloadsApi from "./workloads.js";

export async function listMemory(root: string) {
  const memory = path.join(root, ".uncamp", "memory"),
    events = await readEvents(memory),
    items = await currentItems(events, root),
    ids = await identities(root);
  return {
    count: items.length,
    entries: items.map((item) => {
      const [decision, user_confirmed] = entryDecision(item);
      return {
        ...item,
        file: path.join(memory, `${item.event_id}.md`),
        summary: item.recommendations[0].recommendation,
        decision: decision ?? ids[item.id]?.decision ?? null,
        user_confirmed,
      };
    }),
  };
}
export async function viewMemory(root: string, id: string) {
  const memory = path.join(root, ".uncamp", "memory"),
    events = await readEvents(memory),
    items = await currentItems(events, root),
    item = items.find((x) => x.id === id);
  if (!item) throw new SchemaError(`unknown item_id: ${id}`);
  const revisions = events.filter((e) => e.what?.id === id && e.event_type === "item_instruction");
  const chain = [item.event_id];
  let cursor = revisions.find((e) => e.event_id === item.event_id);
  while (cursor?.correction_of) {
    chain.push(cursor.correction_of);
    cursor = revisions.find((e) => e.event_id === cursor!.correction_of);
  }
  const history = chain.reverse();
  const f = path.join(memory, `${item.event_id}.md`);
  return {
    id,
    event_id: item.event_id,
    file: f,
    markdown: await readFile(f, "utf8"),
    history,
    recommendations: item.recommendations,
  };
}
export async function editMemory(root: string, a: any) {
  if (!confirmed(a.sources || [])) throw new SchemaError("editing memory requires a source starting with 'user:'");
  const v = await viewMemory(root, a.item_id);
  if (v.event_id !== a.base_event_id)
    throw new SchemaError("item changed since it was read; reload and reconcile the latest instruction");
  const events = await readEvents(path.join(root, ".uncamp", "memory"));
  const old = events.find((e) => e.event_id === v.event_id);
  const e = {
    ...old,
    event_id: `guidance-${randomUUID()}`,
    recommendations: a.recommendations,
    correction_of: v.event_id,
    created: { at: new Date().toISOString(), source: "observed" },
  };
  await writeEventsMarkdown(path.join(root, ".uncamp", "memory"), [e]);
  return { status: "edited", event_id: e.event_id, revision_of: v.event_id, item_id: a.item_id };
}
export async function deleteMemory(root: string, a: any) {
  if (!confirmed(a.sources || [])) throw new SchemaError("deleting memory requires a source starting with 'user:'");
  const v = await viewMemory(root, a.item_id);
  const files = v.history.map((id) => path.join(root, ".uncamp", "memory", `${id}.md`));
  const destinations = [];
  for (const f of files) destinations.push(await moveMemoryNoteToTrash(root, f));
  const ids = await identities(root);
  delete ids[a.item_id];
  await writeFile(identityFile(root), JSON.stringify(ids, null, 2) + "\n");
  return { status: "moved_to_trash", item_id: a.item_id, files, trash_destinations: destinations };
}
