import { mkdir, readFile, rename, writeFile } from "node:fs/promises";
import path from "node:path";
export type Mode = "default" | "record_only";
export const normalizeMode = (raw: any): Mode =>
  ["record_only", "discovery"].includes(String(raw ?? "").toLowerCase()) ? "record_only" : "default";
export function preferencesPath(root: string) {
  return path.join(root, ".uncamp", "preferences.json");
}
export async function loadPreferences(root: string, opts: { migrate?: boolean } = {}): Promise<any> {
  const file = preferencesPath(root);
  let d: any;
  try {
    d = JSON.parse(await readFile(file, "utf8"));
  } catch {}
  if (!d) {
    try {
      d = JSON.parse(await readFile(path.join(root, ".uncamp", "project-mode.json"), "utf8"));
    } catch {}
    try {
      const old = JSON.parse(await readFile(path.join(root, ".uncamp", "suppressed-items.json"), "utf8"));
      d = { ...d, suppressed_items: old.items ?? old.suppressed_items };
    } catch {}
  }
  const prefs = {
    schema_version: 1,
    updated_at: d?.updated_at ?? "",
    mode: normalizeMode(d?.mode),
    configured: d?.configured ?? true,
    suppressed_items: Array.isArray(d?.suppressed_items) ? d.suppressed_items : [],
    ...(Array.isArray(d?.agents) ? { agents: d.agents } : {}),
  };
  if (opts.migrate !== false && d && !(await exists(file)))
    await writePreferences(root, {
      mode: prefs.mode,
      suppressedItems: prefs.suppressed_items,
      configured: prefs.configured,
      agents: prefs.agents,
    });
  return prefs;
}
async function exists(file: string) {
  try {
    await readFile(file);
    return true;
  } catch {
    return false;
  }
}
export async function writePreferences(
  root: string,
  updates: { mode?: string; suppressedItems?: any[]; configured?: boolean; agents?: string[] } = {},
) {
  if (updates.mode && !["default", "record_only", "discovery", "full"].includes(updates.mode))
    throw new Error(`mode must be default|record_only (or legacy discovery|full), got ${JSON.stringify(updates.mode)}`);
  const old = await loadPreferences(root, { migrate: false }),
    data = {
      schema_version: 1,
      updated_at: new Date().toISOString(),
      mode: updates.mode ? normalizeMode(updates.mode) : old.mode,
      configured: updates.configured ?? old.configured,
      suppressed_items: updates.suppressedItems ?? old.suppressed_items,
      ...((updates.agents ?? old.agents) ? { agents: updates.agents ?? old.agents } : {}),
    };
  const file = preferencesPath(root);
  await mkdir(path.dirname(file), { recursive: true });
  const tmp = `${file}.tmp`;
  await writeFile(tmp, JSON.stringify(data, null, 2) + "\n");
  await rename(tmp, file);
  return file;
}
export const readMode = async (root: string) => (await loadPreferences(root)).mode as Mode;
export const writeMode = (root: string, mode: string) => writePreferences(root, { mode });
export async function suppress(root: string, input: { location: string; whatId?: string; name?: string }) {
  if (!input.location.trim()) throw new Error("location required");
  const p = await loadPreferences(root);
  const rows = [
    ...p.suppressed_items.filter((x: any) => !(x.location === input.location && x.what_id === (input.whatId ?? null))),
    {
      location: input.location,
      what_id: input.whatId ?? null,
      name: input.name ?? null,
      suppressed_at: new Date().toISOString(),
    },
  ];
  return writePreferences(root, { suppressedItems: rows });
}
export async function unsuppress(root: string, input: { location?: string; whatId?: string }) {
  if (!input.location && !input.whatId) throw new Error("location or what_id required");
  const p = await loadPreferences(root);
  return writePreferences(root, {
    suppressedItems: p.suppressed_items.filter(
      (x: any) => !(input.whatId ? x.what_id === input.whatId : x.location === input.location),
    ),
  });
}
export async function isSuppressed(
  root: string | undefined,
  input: { location?: string; whatId?: string },
): Promise<boolean> {
  if (!root) return false;
  const p = await loadPreferences(root),
    loc = (input.location || "").trim(),
    wid = input.whatId || undefined;
  return p.suppressed_items.some((x: any) => {
    if (wid && x.what_id === wid) return true;
    if (!loc) return false;
    if (x.location === loc) return !x.what_id || x.what_id === wid;
    return (
      !x.what_id &&
      loc.startsWith("/") &&
      (loc === x.location || loc.startsWith(String(x.location).replace(/\/$/, "") + "/"))
    );
  });
}
export async function findProjectRoot(start: string): Promise<string | undefined> {
  let cur = path.resolve(start);
  for (let i = 0; i < 64; i++) {
    try {
      await readFile(path.join(cur, ".uncamp", "preferences.json"));
      return cur;
    } catch {}
    if (path.dirname(cur) === cur) break;
    cur = path.dirname(cur);
  }
  return undefined;
}
export async function refuseTrashIfRecordOnly(start: string) {
  const root = await findProjectRoot(start);
  if (root && (await loadPreferences(root)).mode === "record_only")
    throw new Error("record-only: project mode forbids Trash; record Item/Actions only");
}
