import { mkdir, open, readFile, rename, writeFile, unlink } from "node:fs/promises";
import path from "node:path";

export class SchemaError extends Error {
  name = "SchemaError";
}
export const record = (v: unknown, label: string): Record<string, any> => {
  if (!v || typeof v !== "object" || Array.isArray(v)) throw new SchemaError(`${label} must be an object`);
  return v as Record<string, any>;
};
export const required = (v: unknown, label: string): string => {
  if (typeof v !== "string" || !v.trim()) throw new SchemaError(`${label} must be a non-empty string`);
  return v;
};
export async function atomicWriteText(file: string, text: string) {
  await mkdir(path.dirname(file), { recursive: true });
  const tmp = path.join(path.dirname(file), `.${path.basename(file)}.${process.pid}.${Date.now()}.tmp`);
  const fh = await open(tmp, "w", 0o600);
  try {
    await fh.writeFile(text, "utf8");
    await fh.sync();
  } finally {
    await fh.close();
  }
  await rename(tmp, file);
}
export async function appendLine(file: string, line: string) {
  await mkdir(path.dirname(file), { recursive: true });
  const fh = await open(file, "a", 0o600);
  try {
    await fh.writeFile(line.replace(/\n?$/, "\n"));
    await fh.sync();
  } finally {
    await fh.close();
  }
}
const lockQueues = new Map<string, Promise<void>>();
export async function withFileLock<T>(target: string, fn: () => Promise<T>, timeoutMs = 10000): Promise<T> {
  const lock = `${target}.lock`,
    prev = lockQueues.get(lock) ?? Promise.resolve();
  let release!: () => void;
  const current = new Promise<void>((r) => (release = r)),
    tail = prev.then(() => current);
  lockQueues.set(lock, tail);
  await prev;
  await mkdir(path.dirname(lock), { recursive: true });
  const deadline = Date.now() + timeoutMs;
  let handle;
  try {
    while (!handle) {
      try {
        handle = await open(lock, "wx", 0o600);
      } catch (e: any) {
        if (e.code !== "EEXIST" || Date.now() > deadline) throw e;
        await new Promise((r) => setTimeout(r, 20));
      }
    }
    return await fn();
  } finally {
    if (handle) {
      await handle.close();
      await unlink(lock).catch(() => {});
    }
    release();
    if (lockQueues.get(lock) === tail) lockQueues.delete(lock);
  }
}
const secretPatterns = [
  /\bsk-[A-Za-z0-9_-]{8,}\b/g,
  /\bghp_[A-Za-z0-9]{20,}\b/g,
  /\bgithub_pat_[A-Za-z0-9_]{20,}\b/g,
  /\bxox[baprs]-[A-Za-z0-9-]{10,}\b/g,
  /\b(api[_-]?key|token|password|secret)\s*[:=]\s*\S+/gi,
  /\bBearer\s+[A-Za-z0-9._-]+/gi,
];
export function redactText(value: string): string {
  return secretPatterns.reduce((s, re) => s.replace(re, "[redacted]"), value);
}
const fmt = (v: any): string =>
  v === null || v === undefined
    ? "null"
    : typeof v === "boolean"
      ? String(v)
      : typeof v === "string"
        ? v.includes("\n") || /^[\[{]/.test(v)
          ? JSON.stringify(v)
          : v
        : JSON.stringify(v);
export function dumpFrontmatter(data: Record<string, any>, body = ""): string {
  const lines = ["---", ...Object.entries(data).map(([k, v]) => `${k}: ${fmt(v)}`), "---"];
  return `${lines.join("\n")}${body ? `\n\n${body.trimEnd()}\n` : "\n"}`;
}
function parse(raw: string): any {
  if (["null", "~", ""].includes(raw)) return null;
  if (raw === "true") return true;
  if (raw === "false") return false;
  if (/^-?\d+$/.test(raw)) return Number(raw);
  if (/^[{[\"]/.test(raw)) {
    try {
      return JSON.parse(raw);
    } catch {}
  }
  return raw;
}
export function loadFrontmatter(text: string): [Record<string, any>, string] {
  const m = text.replace(/^\uFEFF/, "").match(/^---\s*\n([\s\S]*?)\n---\n?([\s\S]*)$/);
  if (!m) return [{}, text];
  const data: Record<string, any> = {};
  for (const line of m[1]!.split("\n")) {
    if (!line.trim() || line.trim().startsWith("#")) continue;
    const i = line.indexOf(":");
    if (i >= 0) data[line.slice(0, i).trim()] = parse(line.slice(i + 1).trim());
  }
  return [data, m[2]!];
}
export const normalizeLocation = (value: string): string =>
  value.startsWith("runtime://")
    ? value
    : value.startsWith("~/")
      ? path.resolve(value.replace(/^~/, process.env.HOME ?? ""))
      : path.normalize(value);
function runtimeIdentity(value: any, label: string) {
  const x = record(value, label);
  const kind = required(x.kind, `${label}.kind`),
    id = required(x.id, `${label}.id`);
  if (kind === "process") {
    required(x.started_at, `${label}.started_at`);
    if (!required(x.executable, `${label}.executable`).startsWith("/"))
      throw new SchemaError(`${label}.executable must be an absolute executable path`);
  }
  if (x.started_at != null && typeof x.started_at !== "string")
    throw new SchemaError(`${label}.started_at must be a string`);
  return {
    kind,
    id,
    ...Object.fromEntries(["started_at", "executable", "name"].filter((k) => x[k] != null).map((k) => [k, x[k]])),
  };
}
function validateRuntimeLocation(location: string, identity: any) {
  const m = location.match(/^runtime:\/\/([^/]+)\/([^/?#]+)$/);
  if (!m || m[1] !== identity.kind || decodeURIComponent(m[2]!) !== identity.id)
    throw new SchemaError("what.location must match its runtime identity kind and id");
}
export function validateMemoryEvent(e: Record<string, any>) {
  record(e, "event");
  required(e.event_id, "event_id");
  const item = e.event_type === "item_instruction";
  if (
    ![
      "artifact",
      "setup_change",
      "cleanup_outcome",
      "coverage_receipt",
      "correction",
      "lesson",
      "decision",
      "cleanup_proposal",
      "item_instruction",
      "resource_observation",
    ].includes(e.event_type)
  )
    throw new SchemaError("event_type is invalid");
  if (e.schema_version !== (item ? 2 : 1))
    throw new SchemaError(`${e.event_type} schema_version must be ${item ? 2 : 1}`);
  const w = record(e.what, "what"),
    unsupported = Object.keys(w).filter(
      (k) => !["id", "name", "kind", "location", "bytes", "completeness", "runtime_identity"].includes(k),
    );
  if (unsupported.length)
    throw new SchemaError(`unsupported resource identity fields: ${unsupported.sort().join(", ")}`);
  required(w.id, "what.id");
  required(w.kind, "what.kind");
  w.location = normalizeLocation(required(w.location, "what.location"));
  if (w.runtime_identity) {
    w.runtime_identity = runtimeIdentity(w.runtime_identity, "what.runtime_identity");
    if (!w.location.startsWith("runtime://"))
      throw new SchemaError("what.runtime_identity requires a runtime:// location");
    validateRuntimeLocation(w.location, w.runtime_identity);
  } else if (w.location.startsWith("runtime://"))
    throw new SchemaError("runtime item locations require what.runtime_identity");
  if (item) {
    const extras = Object.keys(e).filter(
      (k) =>
        ![
          "schema_version",
          "event_id",
          "event_type",
          "status",
          "claim",
          "what",
          "agent",
          "project",
          "created",
          "correction_of",
          "recommendations",
          "approvals",
          "review",
          "resource_observation",
          "proposal",
          "cleanup",
          "attribution",
        ].includes(k),
    );
    if (extras.length) throw new SchemaError(`unsupported resource guidance fields: ${extras.sort().join(", ")}`);
    required(w.name, "what.name");
    if (!(w.location.startsWith("/") || w.location.startsWith("runtime://")))
      throw new SchemaError("resource guidance requires an exact filesystem or runtime location");
    if (!Array.isArray(e.recommendations) || !e.recommendations.length)
      throw new SchemaError("recommendations must contain at least one situation");
    for (let i = 0; i < e.recommendations.length; i++) {
      const r = record(e.recommendations[i], `recommendations[${i}]`);
      for (const k of ["situation", "recommendation", "scope", "evidence"])
        required(r[k], `recommendations[${i}].${k}`);
      for (const k of ["conditions", "rechecks", "sources"]) {
        if (!Array.isArray(r[k])) throw new SchemaError(`recommendations[${i}].${k} must be a list`);
        for (const x of r[k]) required(x, `recommendations[${i}].${k}[]`);
      }
      if (!r.sources.length) throw new SchemaError(`recommendations[${i}].sources must be non-empty`);
    }
  } else {
    if (e.recommendations) throw new SchemaError("recommendations belong to item_instruction events");
    required(e.why, "why");
    required(e.can_go_when, "can_go_when");
    if (!Array.isArray(e.evidence_ids) || (!e.evidence_ids.length && e.attribution?.label !== "unattributed"))
      throw new SchemaError("evidence_ids must be non-empty");
    if (
      e.action != null &&
      (!required(e.action, "action") || e.action.length > 32 || e.action.trim().split(/\s+/).length > 2)
    )
      throw new SchemaError("action must be a concise label of one or two words");
  }
  if (!["observed", "inferred", "verified"].includes(e.claim))
    throw new SchemaError("claim must be observed, inferred, or verified");
  const agent = record(e.agent, "agent"),
    project = record(e.project, "project"),
    created = record(e.created, "created");
  required(agent.harness, "agent.harness");
  required(agent.session_id, "agent.session_id");
  required(project.id, "project.id");
  if (project.consumers != null && !Array.isArray(project.consumers))
    throw new SchemaError("project.consumers must be a list");
  required(created.at, "created.at");
  if (!["observed", "inferred", "discovered"].includes(e.created.source))
    throw new SchemaError("created.source must be observed, inferred, or discovered");
  if (!Object.hasOwn(e, "correction_of"))
    throw new SchemaError("correction_of is required (use null when not a correction)");
  if (w.bytes != null && !Number.isInteger(w.bytes)) throw new SchemaError("what.bytes must be an int or null");
  if (w.completeness != null && !["known", "partial", "unknown"].includes(w.completeness))
    throw new SchemaError("what.completeness must be known, partial, unknown, or absent");
  if (e.approvals != null) {
    if (!Array.isArray(e.approvals)) throw new SchemaError("approvals must be a list");
    for (const a of e.approvals) {
      if (!a || typeof a !== "object") throw new SchemaError("approvals entries must be objects");
      required(a.path || a.location, "approvals[].path");
      required(a.fingerprint || a.expected_fingerprint, "approvals[].fingerprint");
    }
  }
  if (e.resource_observation != null) {
    if (e.event_type !== "resource_observation")
      throw new SchemaError("resource_observation belongs to resource_observation events");
    const o = record(e.resource_observation, "resource_observation");
    required(o.scope, "resource_observation.scope");
    required(o.observed_at, "resource_observation.observed_at");
    required(o.source, "resource_observation.source");
    if (o.attribution != null && !["host", "project_process", "session", "unknown"].includes(o.attribution))
      throw new SchemaError("resource_observation.attribution must be host, project_process, session, or unknown");
    if (!Array.isArray(o.readings) || !o.readings.length)
      throw new SchemaError("resource_observation.readings must not be empty");
    const dimensions = [
      "cpu",
      "gpu",
      "memory",
      "temperature",
      "battery",
      "processes",
      "ports",
      "containers",
      "simulators",
      "disk",
      "tokens",
      "energy",
    ];
    for (let i = 0; i < o.readings.length; i++) {
      const r = record(o.readings[i], `resource_observation.readings[${i}]`);
      if (!dimensions.includes(r.dimension))
        throw new SchemaError(`resource_observation.readings[${i}].dimension is invalid`);
      required(r.name, `resource_observation.readings[${i}].name`);
      if (typeof r.value !== "number" || !Number.isFinite(r.value))
        throw new SchemaError(`resource_observation.readings[${i}].value must be finite numeric`);
      required(r.unit, `resource_observation.readings[${i}].unit`);
    }
  }
  if (e.review != null) {
    const r = record(e.review, "review");
    if (e.event_type !== "coverage_receipt") throw new SchemaError("review belongs to coverage_receipt events");
    if (!["completed", "partial", "failed"].includes(r.status))
      throw new SchemaError("review.status must be completed, partial, or failed");
    if (!Array.isArray(r.inspected) || !Array.isArray(r.unreviewed))
      throw new SchemaError("review.inspected and review.unreviewed must be lists");
    if (r.status === "completed" && r.unreviewed.length)
      throw new SchemaError("completed review cannot contain unreviewed scope");
  }
  if (e.proposal != null) {
    const p = record(e.proposal, "proposal");
    if (e.event_type !== "cleanup_proposal") throw new SchemaError("proposal belongs to cleanup_proposal events");
    required(p.action, "proposal.action");
    if (p.action !== "move_to_trash") throw new SchemaError("unsupported proposal action");
    required(p.reason, "proposal.reason");
    if (e.claim !== "verified") throw new SchemaError("cleanup proposal must have verified evidence");
  }
  if (e.cleanup != null) {
    const c = record(e.cleanup, "cleanup");
    if (e.event_type !== "cleanup_outcome") throw new SchemaError("cleanup belongs to cleanup_outcome events");
    const allowed = [
      "moved",
      "restored",
      "kept",
      "kept_always",
      "skipped",
      "failed",
      "nothing_to_clean",
      "tool_removed",
      "stopped",
      "stopped_default",
      "restarted",
    ];
    if (!allowed.includes(c.outcome)) throw new SchemaError("invalid cleanup.outcome");
    required(c.operation_id, "cleanup.operation_id");
    if (c.outcome === "moved") required(c.trash_destination, "cleanup.trash_destination");
    if (c.outcome === "tool_removed") {
      required(c.tool, "cleanup.tool");
      if (c.trash_destination) throw new SchemaError("tool_removed must not claim a trash_destination");
    }
    if (["stopped", "stopped_default", "restarted"].includes(c.outcome)) {
      if (w.bytes != null && w.bytes !== 0)
        throw new SchemaError("stopped workload outcomes cannot claim reclaimed bytes");
      if (!c.runtime_identity) throw new SchemaError("stopped outcomes require cleanup.runtime_identity");
      c.runtime_identity = runtimeIdentity(c.runtime_identity, "cleanup.runtime_identity");
      if (!w.location.startsWith("runtime://"))
        throw new SchemaError("stopped outcomes require a runtime:// what.location");
      validateRuntimeLocation(w.location, c.runtime_identity);
      if (JSON.stringify(w.runtime_identity) !== JSON.stringify(c.runtime_identity))
        throw new SchemaError("stopped outcome identity must match what.runtime_identity");
    }
    if (c.outcome === "nothing_to_clean") {
      if (w.bytes != null && w.bytes !== 0) throw new SchemaError("nothing_to_clean cannot claim cleaned bytes");
      if (c.scope_complete !== true) throw new SchemaError("nothing_to_clean requires a completed inspection");
      if (!Array.isArray(c.reviewed_paths) || !c.reviewed_paths.length)
        throw new SchemaError("nothing_to_clean requires the inspected paths");
    }
  }
  return e;
}
export const readText = (p: string) => readFile(p, "utf8");
