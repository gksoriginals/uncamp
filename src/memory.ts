import { mkdir, readdir, readFile, stat } from "node:fs/promises";
import path from "node:path";
import {
  appendLine,
  atomicWriteText,
  dumpFrontmatter,
  loadFrontmatter,
  normalizeLocation,
  redactText,
  validateMemoryEvent,
  SchemaError,
} from "./core.js";
import { isUncampState } from "./trash.js";

export const defaultMemoryDir = (root: string) => path.join(path.resolve(root), ".uncamp", "memory");
export const defaultMemoryLog = (root: string) => path.join(path.resolve(root), ".uncamp", "memory.jsonl");
function sanitize(raw: any, redact = true) {
  const e = structuredClone(raw);
  if (redact && typeof e.why === "string") e.why = redactText(e.why);
  if (redact && Array.isArray(e.recommendations))
    for (const r of e.recommendations)
      for (const k of ["situation", "recommendation", "scope", "evidence", "conditions", "rechecks", "sources"])
        if (typeof r[k] === "string") r[k] = redactText(r[k]);
        else if (Array.isArray(r[k])) r[k] = r[k].map((x: any) => (typeof x === "string" ? redactText(x) : x));
  return validateMemoryEvent(e);
}
function toMeta(e: any) {
  const w = e.what ?? {},
    a = e.agent ?? {},
    p = e.project ?? {},
    c = e.created ?? {},
    g = e.event_type === "item_instruction";
  const m: any = {
    schema_version: e.schema_version,
    event_id: e.event_id,
    event_type: e.event_type,
    status: e.status ?? "active",
    claim: e.claim,
    "what.id": w.id,
    "what.name": w.name,
    "what.kind": w.kind,
    "what.location": w.location,
    "what.bytes": w.bytes ?? null,
    "what.completeness": w.completeness ?? null,
    "agent.harness": a.harness,
    "agent.session_id": a.session_id,
    "project.id": p.id,
    "project.consumers": p.consumers ?? [],
    "created.at": c.at,
    "created.source": c.source,
    correction_of: e.correction_of,
  };
  if (g) m.recommendations = e.recommendations;
  else {
    m.action = e.action ?? null;
    m.can_go_when = e.can_go_when;
    m.evidence_ids = e.evidence_ids ?? [];
  }
  for (const k of ["runtime_identity"]) if (w[k] != null) m[`what.${k}`] = w[k];
  for (const k of ["cleanup", "review", "resource_observation", "proposal", "approvals", "attribution"])
    if (e[k] != null) m[k] = e[k];
  return [m, g ? "" : `${(e.why ?? "").trim()}\n`] as const;
}
function fromMeta(m: any, body: string): any {
  const g = m.event_type === "item_instruction";
  const e: any = {
    schema_version: Number(m.schema_version || 1),
    event_id: m.event_id,
    event_type: m.event_type,
    status: m.status ?? "active",
    what: {
      id: m["what.id"],
      name: m["what.name"],
      kind: m["what.kind"],
      location: m["what.location"],
      bytes: m["what.bytes"],
      completeness: m["what.completeness"],
    },
    claim: m.claim,
    agent: { harness: m["agent.harness"], session_id: m["agent.session_id"] },
    project: { id: m["project.id"], consumers: m["project.consumers"] ?? [] },
    created: { at: m["created.at"], source: m["created.source"] },
    correction_of: m.correction_of,
  };
  if (g) e.recommendations = m.recommendations ?? [];
  else
    Object.assign(e, {
      action: m.action,
      why: body.trim(),
      can_go_when: m.can_go_when,
      evidence_ids: m.evidence_ids ?? [],
    });
  if (m["what.runtime_identity"]) e.what.runtime_identity = m["what.runtime_identity"];
  for (const k of ["cleanup", "review", "resource_observation", "proposal", "approvals", "attribution"])
    if (m[k] !== undefined) e[k] = m[k];
  return e;
}
export async function writeEventsMarkdown(dir: string, events: any[], opts: { redact?: boolean } = {}) {
  await mkdir(dir, { recursive: true });
  const written = [];
  for (const raw of events) {
    const e = sanitize(raw, opts.redact !== false);
    if (e.event_type === "item_instruction") {
      const current = await currentItems(await readEvents(dir));
      const prev = current.find((x) => x.id === e.what.id);
      if (prev && e.correction_of !== prev.event_id)
        throw new SchemaError("item changed since it was read; reload and reconcile the latest instruction");
      if (prev && prev.location !== e.what.location && !e.correction_of)
        throw new SchemaError("moving an item requires a revision of its stable what.id");
    }
    e.status ??= "active";
    const [meta, body] = toMeta(e);
    const file = path.join(dir, `${String(e.event_id).replace(/[^a-zA-Z0-9._-]+/g, "_")}.md`);
    try {
      await stat(file);
      if (e.event_type === "item_instruction")
        throw new SchemaError("item revisions require a new event_id; history must not be overwritten");
    } catch (err: any) {
      if (err?.code !== "ENOENT") throw err;
    }
    await atomicWriteText(file, dumpFrontmatter(meta, body));
    written.push(e);
  }
  if (!written.length) throw new SchemaError("at least one memory event is required");
  return written;
}
export async function appendEvents(file: string, events: any[], redact = true) {
  const rows = events.map((e) => sanitize(e, redact));
  for (const e of rows) await appendLine(file, JSON.stringify(e));
  if (!rows.length) throw new SchemaError("at least one memory event is required");
  return rows;
}
export async function readEvents(source: string): Promise<any[]> {
  let s;
  try {
    s = await stat(source);
  } catch {
    return [];
  }
  if (s.isDirectory()) {
    const files = (await readdir(source)).filter((f) => f.endsWith(".md")).sort();
    const out = [];
    for (const f of files) {
      const [meta, body] = loadFrontmatter(await readFile(path.join(source, f), "utf8"));
      if (meta.event_id) out.push(fromMeta(meta, body));
    }
    return out;
  }
  const text = await readFile(source, "utf8");
  return text
    .split(/\r?\n/)
    .filter(Boolean)
    .map((l, i) => {
      try {
        return JSON.parse(l);
      } catch {
        throw new SchemaError(`torn or invalid JSONL at ${source}:${i + 1}`);
      }
    });
}
export async function currentItems(events: any[], root?: string) {
  const corrected = new Set(events.map((e) => e.correction_of).filter(Boolean));
  const rows = [];
  for (const e of events) {
    if (e.event_type !== "item_instruction") continue;
    if (e.schema_version !== 2) throw new SchemaError("item_instruction schema_version must be 2");
    if (corrected.has(e.event_id) || e.status === "inactive") continue;
    const loc = normalizeLocation(e.what.location);
    if (!(loc.startsWith("/") || loc.startsWith("runtime://"))) continue;
    if (loc.startsWith("/") && isUncampState(loc)) continue;
    if (root) {
      const { isSuppressed } = await import("./preferences.js");
      if (await isSuppressed(root, { location: loc, whatId: e.what.id })) continue;
    }
    if ((e.status ?? "active") !== "active") continue;
    rows.push({
      id: e.what.id,
      name: e.what.name,
      kind: e.what.kind,
      location: loc,
      event_id: e.event_id,
      claim: e.claim,
      agent: e.agent?.harness,
      recommendations: e.recommendations,
    });
  }
  return rows.sort((a, b) => a.kind.localeCompare(b.kind) || a.name.localeCompare(b.name) || a.id.localeCompare(b.id));
}
