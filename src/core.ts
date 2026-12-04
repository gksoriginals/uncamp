import { mkdir, open, lstat, rename, unlink } from "node:fs/promises";
import path from "node:path";
import { realpathSync } from "node:fs";

export class SchemaError extends Error {
  name = "SchemaError";
}
export async function atomicWriteText(file: string, text: string) {
  await mkdir(path.dirname(file), { recursive: true });
  const tmp = path.join(path.dirname(file), `.${path.basename(file)}.${process.pid}.${Date.now()}.tmp`);
  const fh = await open(tmp, "wx", 0o600);
  try {
    await fh.writeFile(text, "utf8");
    await fh.sync();
  } finally {
    await fh.close();
  }
  await rename(tmp, file);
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
/** Refuse symlinked state components; callers never follow state outside the project. */
export async function statePath(root: string, ...parts: string[]) {
  const base = path.resolve(root),
    target = path.resolve(base, ".uncamp", ...parts);
  if (!target.startsWith(path.join(base, ".uncamp") + path.sep) && target !== path.join(base, ".uncamp"))
    throw new SchemaError("outside project state");
  const relative = path.relative(base, target).split(path.sep);
  let current = base;
  for (const part of relative) {
    current = path.join(current, part);
    try {
      if ((await lstat(current)).isSymbolicLink()) throw new SchemaError(`symlinked state: ${current}`);
    } catch (e: any) {
      if (e.code !== "ENOENT") throw e;
    }
  }
  return target;
}
/** Normalize filesystem aliases even when the final component does not exist yet. */
export function canonicalPath(input: string): string {
  const value = path.resolve(input);
  try {
    return realpathSync(value);
  } catch {
    const parent = path.dirname(value);
    return parent === value ? value : path.join(canonicalPath(parent), path.basename(value));
  }
}
