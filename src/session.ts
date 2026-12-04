import { mkdir, readFile, writeFile } from "node:fs/promises";
import path from "node:path";
import { randomUUID } from "node:crypto";
import { processFact, listProcesses, identityMatches, stopProcess, listeningPid, childrenOf } from "./workloads.js";
import { SchemaError } from "./core.js";
const safe = (id: string) => {
  if (!id?.trim()) throw new SchemaError("session_id is required");
  return id.replace(/[^\p{L}\p{N}_-]/gu, "_").slice(0, 120);
};
const file = (root: string, id: string) => path.join(root, ".uncamp", "sessions", `${safe(id)}.json`);
export function undecided(rows: any[]) {
  return (rows ?? []).filter((row: any) => !row.decision);
}
export function decisionMessage(rows: any[]) {
  const pending = undecided(rows);
  if (!pending.length) return "";
  const labels = pending.map((row: any) => `${row.pid}${row.reason ? ` (${row.reason})` : ""}`).join(", ");
  return `Before you finish, decide what should happen to each noted workload: ${labels}. Use uncamp_record_resource_decision with decision 'stop' or 'keep'. A keep requires the user's own words as a source starting with 'user:'; ask if unclear.`;
}
export async function readSession(root: string, id: string) {
  try {
    return JSON.parse(await readFile(file(root, id), "utf8"));
  } catch (e: any) {
    if (e.code === "ENOENT") throw new SchemaError(`no session file at ${file(root, id)}`);
    throw e;
  }
}
export async function writeSession(root: string, d: any) {
  const f = file(root, d.session_id);
  await mkdir(path.dirname(f), { recursive: true });
  await writeFile(f, JSON.stringify(d, null, 2) + "\n");
  return f;
}
export async function getSession(root: string, id?: string) {
  const sid =
    id ||
    process.env.CODEX_THREAD_ID ||
    process.env.CURSOR_SESSION_ID ||
    process.env.CLAUDE_SESSION_ID ||
    `local-${process.pid}`;
  const f = file(root, sid);
  try {
    return {
      session: JSON.parse(await readFile(f, "utf8")),
      workloads: JSON.parse(await readFile(f, "utf8")).workloads ?? [],
      session_id: sid,
    };
  } catch {
    return { session: null, workloads: [], session_id: sid };
  }
}
export async function noteWorkload(
  root: string,
  args: { pid: number; session_id?: string; kind?: string; reason?: string; port?: number; agent?: string },
) {
  const sid =
      args.session_id ||
      process.env.CODEX_THREAD_ID ||
      process.env.CURSOR_SESSION_ID ||
      process.env.CLAUDE_SESSION_ID ||
      `local-${process.pid}`,
    p = processFact(args.pid);
  if (!p) throw new SchemaError(`workload ${args.pid} is not a live process`);
  let d: any;
  try {
    d = await readSession(root, sid);
  } catch {
    d = {
      schema_version: 1,
      session_id: sid,
      project_id: path.basename(root),
      project_root: root,
      agent: args.agent || "unknown",
      started_at: new Date().toISOString(),
      ended_at: null,
      host_anchor: null,
      workloads: [],
    };
  }
  if (d.ended_at) {
    d = { ...d, started_at: new Date().toISOString(), ended_at: null, workloads: [] };
  }
  const note: any = {
    pid: p.pid,
    ppid: p.ppid,
    pgid: p.pgid,
    started_at: p.started_at,
    command: p.command,
    kind: args.kind || "process",
    noted_at: new Date().toISOString(),
  };
  if (args.reason?.trim()) note.reason = args.reason.trim();
  if (args.port) note.ports = [args.port];
  const rows = (d.workloads ?? []).filter((x: any) => !(x.pid === note.pid && x.started_at === note.started_at));
  d.workloads = [...rows, note];
  await writeSession(root, d);
  return { session_id: sid, workloads: d.workloads };
}
export async function decideWorkload(root: string, pid: number, decision: string, eventId: string, sid: string) {
  const d = await readSession(root, sid);
  const row = d.workloads?.find((x: any) => x.pid === pid);
  if (!row)
    throw new SchemaError(`resource ${pid} was not noted in this session; note it with uncamp_note_workload first`);
  row.decision = { outcome: decision, event_id: eventId, at: new Date().toISOString() };
  await writeSession(root, d);
  return d.workloads;
}
export async function finishSession(root: string, sid?: string) {
  const s = await getSession(root, sid);
  if (!s.session) return { session_id: s.session_id, session: null };
  const d = s.session;
  if (d.ended_at) return { session_id: s.session_id, session: d };
  const missing = (d.workloads ?? []).filter((r: any) => !r.decision);
  if (missing.length)
    throw new SchemaError(
      `Not closed: no end-of-task decision is recorded for ${missing.map((r: any) => r.pid + (r.reason ? ` (${r.reason})` : "")).join(", ")}. For each one, call uncamp_record_resource_decision with decision 'stop' (then stop it) or 'keep'. A keep needs the user's own words, asking to leave it running after the task, as a source starting with 'user:' (if unsure, ask the user first), or memory_event_id of a memory entry the user confirmed. If an existing memory entry already covers it, pass that entry's memory_event_id. Then finish again.`,
    );
  d.workloads = await Promise.all(
    (d.workloads ?? []).map(async (r: any) => ({
      ...Object.fromEntries(
        ["pid", "kind", "reason", "started_at", "command", "decision"]
          .filter((k) => r[k] !== undefined)
          .map((k) => [k, r[k]]),
      ),
      running: (() => {
        const p = processFact(r.pid);
        return !!p && identityMatches(p, r);
      })(),
    })),
  );
  d.ended_at = new Date().toISOString();
  await writeSession(root, d);
  return { session_id: s.session_id, session: d };
}
export async function stopNoted(root: string, pid: number, sid?: string, grace = 5) {
  const s = await getSession(root, sid);
  const row = s.workloads.find((x: any) => x.pid === pid);
  if (!row)
    throw new SchemaError(`workload ${pid} was not noted in this session; note it with uncamp_note_workload first`);
  if (!row.started_at)
    throw new SchemaError(`workload ${pid} has no verified identity; stop it with the project's native lifecycle`);
  const live = processFact(pid);
  if (!live || !identityMatches(live, row))
    return {
      pid,
      session_id: s.session_id,
      stopped: false,
      gone: true,
      detail: "The noted process is no longer running (or its PID now belongs to another process).",
    };
  const result = stopProcess(pid, grace);
  return {
    pid,
    session_id: s.session_id,
    ...result,
    detail: result.gone
      ? "Stopped and verified gone."
      : "The process is still running after SIGKILL; check it natively.",
  };
}
