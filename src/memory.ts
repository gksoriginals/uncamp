import { readFile, readdir } from "node:fs/promises";
import { createHash } from "node:crypto";
import { atomicWriteText, redactText, SchemaError, statePath, withFileLock } from "./core.js";

export const contentHash = (text: string) => createHash("sha256").update(text).digest("hex");
export function noteName(name: string) {
  if (!/^[a-z0-9][a-z0-9-]{0,79}\.md$/.test(name))
    throw new SchemaError("use a resource filename such as postgres.md (lowercase letters, numbers and hyphens)");
  return name;
}
export async function withMemoryLock<T>(root: string, fn: () => Promise<T>) {
  const lock = await statePath(root, "memory");
  await statePath(root, "memory.lock");
  return withFileLock(lock, fn);
}
function headings(markdown: string) {
  return [...markdown.matchAll(/^## (.+)$/gm)].map((x) => x[1]);
}
export async function readMemory(root: string, name: string, revision?: string, includeRevisions = false) {
  noteName(name);
  if (revision && !/^[a-f0-9]{64}$/.test(revision)) throw new SchemaError("invalid revision hash");
  const file = revision
    ? await statePath(root, "memory", ".history", name, revision + ".md")
    : await statePath(root, "memory", name);
  const markdown = await readFile(file, "utf8");
  if (markdown.startsWith("---"))
    throw new SchemaError("legacy frontmatter memory is not supported; original left untouched");
  let revisions: string[] | undefined;
  if (includeRevisions) {
    const history = await statePath(root, "memory", ".history", name);
    try { revisions = (await readdir(history)).filter(f => /^[a-f0-9]{64}\.md$/.test(f)).map(f => f.slice(0, -3)).sort(); }
    catch (e: any) { if (e.code === "ENOENT") revisions = []; else throw e; }
  }
  return { name, path: file, hash: contentHash(markdown), markdown, ...(revisions ? { revisions } : {}) };
}
export async function listMemory(root: string) {
  const dir = await statePath(root, "memory");
  let files;
  try {
    files = await readdir(dir, { withFileTypes: true });
  } catch (e: any) {
    if (e.code !== "ENOENT") throw e;
    return { notes: [], unsupported_files: [] };
  }
  const notes = [],
    unsupported_files = [];
  for (const file of files.sort((a, b) => a.name.localeCompare(b.name))) {
    if (file.name === ".history") continue;
    if (!file.isFile() || !/^[a-z0-9][a-z0-9-]{0,79}\.md$/.test(file.name)) {
      unsupported_files.push(file.name);
      continue;
    }
    const full = await statePath(root, "memory", file.name);
    const text = await readFile(full, "utf8");
    if (text.startsWith("---")) {
      unsupported_files.push(file.name);
      continue;
    }
    notes.push({ name: file.name, title: text.match(/^# (.+)$/m)?.[1] ?? file.name, situations: headings(text) });
  }
  return { notes, unsupported_files };
}
/** Caller chooses a meaningful name; collisions never silently overwrite another note. */
export async function writeMemory(root: string, name: string, markdown: string, expectedHash?: string) {
  noteName(name);
  const text = redactText(markdown.trim()) + "\n";
  if (!/^# .+/m.test(text) || !headings(text).length)
    throw new SchemaError("a note needs a resource title (#) and a situation heading (##)");
  if (text.startsWith("---")) throw new SchemaError("write plain Markdown without frontmatter");
  return withMemoryLock(root, async () => {
    const file = await statePath(root, "memory", name);
    let old: string | null = null;
    try {
      old = await readFile(file, "utf8");
    } catch (e: any) {
      if (e.code !== "ENOENT") throw e;
    }
    if (old?.startsWith("---")) throw new SchemaError("refusing to overwrite unsupported legacy memory");
    if (old === null && expectedHash !== undefined)
      throw new SchemaError("note does not exist; omit expected_hash to create it");
    if (old !== null && contentHash(old) !== expectedHash)
      throw new SchemaError("memory changed since it was read, or filename already exists; read and reconcile first");
    if (old !== null && old !== text) {
      const revision = await statePath(root, "memory", ".history", name, contentHash(old) + ".md");
      await atomicWriteText(revision, old);
    }
    if (old !== text) await atomicWriteText(file, text);
    return { name, path: file, hash: contentHash(text) };
  });
}

/** Preserve a baseline before opening an editable native file; no watcher or editor lock implied. */
export async function prepareMemoryEdit(root: string, name: string, includeRevisions = false) {
  return withMemoryLock(root, async () => {
    const note = await readMemory(root, name, undefined, includeRevisions);
    const baseline = await statePath(root, "memory", ".history", name, note.hash + ".md");
    await atomicWriteText(baseline, note.markdown);
    return { ...note, baseline_revision: note.hash };
  });
}

/** Published guidance is an explicit copy. Local memory and its revision history never move. */
export async function listSharedMemory(root: string) {
  const dir = await statePath(root, "shared");
  let entries;
  try { entries = await readdir(dir, { withFileTypes: true }); }
  catch (e: any) { if (e.code === "ENOENT") return { notes: [], unsupported_files: [] }; throw e; }
  const notes = [], unsupported_files = [];
  for (const entry of entries.sort((a, b) => a.name.localeCompare(b.name))) {
    if (!entry.isFile() || !/^[a-z0-9][a-z0-9-]{0,79}\.md$/.test(entry.name)) {
      unsupported_files.push(entry.name);
      continue;
    }
    const file = await statePath(root, "shared", entry.name);
    const markdown = await readFile(file, "utf8");
    if (markdown.startsWith("---")) { unsupported_files.push(entry.name); continue; }
    notes.push({ name: entry.name, title: markdown.match(/^# (.+)$/m)?.[1] ?? entry.name, situations: headings(markdown) });
  }
  return { notes, unsupported_files };
}

export async function readSharedMemory(root: string, name: string) {
  noteName(name);
  const file = await statePath(root, "shared", name);
  const markdown = await readFile(file, "utf8");
  if (markdown.startsWith("---")) throw new SchemaError("unsupported shared guidance; original left untouched");
  return { name, path: file, hash: contentHash(markdown), markdown };
}

export async function publishSharedMemory(root: string, name: string, markdown: string, sourceHash: string, expectedHash?: string) {
  noteName(name);
  if (!/^[a-f0-9]{64}$/.test(sourceHash)) throw new SchemaError("invalid source hash");
  const source = await readMemory(root, name);
  if (source.hash !== sourceHash) throw new SchemaError("local guidance changed; review the current note again");
  const text = markdown.trim() + "\n";
  if (!/^# .+/m.test(text) || !headings(text).length || text.startsWith("---"))
    throw new SchemaError("shared guidance needs plain Markdown with a resource title and situation heading");
  if (redactText(text) !== text) throw new SchemaError("shared guidance contains a recognizable secret; remove it before publishing");
  if (/(?:\/Users\/[^\s/]+|\/home\/[^\s/]+|[A-Za-z]:\\Users\\[^\s\\]+)/.test(text))
    throw new SchemaError("shared guidance contains a user-specific home path; replace it with a portable instruction");
  return withMemoryLock(root, async () => {
    if ((await readMemory(root, name)).hash !== sourceHash)
      throw new SchemaError("local guidance changed; review the current note again");
    const file = await statePath(root, "shared", name);
    let old: string | null = null;
    try { old = await readFile(file, "utf8"); }
    catch (e: any) { if (e.code !== "ENOENT") throw e; }
    if (old === null && expectedHash !== undefined) throw new SchemaError("shared note does not exist; omit expected_hash");
    if (old !== null && contentHash(old) !== expectedHash) throw new SchemaError("shared guidance changed; read and reconcile first");
    if (old !== text) await atomicWriteText(file, text);
    return { name, path: file, hash: contentHash(text), source_hash: sourceHash };
  });
}
