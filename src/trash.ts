/** Fingerprinting and retirement confirmation. This module never moves or deletes files. */
import { lstat, readdir, readFile, readlink } from "node:fs/promises";
import path from "node:path";
import { createHash } from "node:crypto";
import { SchemaError } from "./core.js";
export class TrashError extends SchemaError {
  constructor(message: string) {
    super(message);
    this.name = "TrashError";
  }
}

export async function confirmRetired(original: string, destination: string): Promise<void> {
  try {
    const originalPath = path.resolve(original);
    if ((await fingerprint(originalPath)) !== "missing")
      throw new TrashError("The original path is still in place; leave it, report it and ask.");
    if (!path.isAbsolute(destination))
      throw new TrashError("The retirement destination must be an absolute path.");
    const relative = path.relative(originalPath, destination);
    if (!relative || (!path.isAbsolute(relative) && relative !== ".." && !relative.startsWith(".." + path.sep)))
      throw new TrashError("The retirement destination must be different from and outside the original path.");
    if ((await fingerprint(destination)) === "missing")
      throw new TrashError("The retirement destination is missing.");
  } catch (error) {
    if (error instanceof TrashError) throw error;
    throw new TrashError("The retirement paths could not be verified.");
  }
}
export async function fingerprint(target: string): Promise<string> {
  let s;
  try {
    s = await lstat(target);
  } catch (e: any) {
    if (e.code === "ENOENT" || e.code === "ENOTDIR") return "missing";
    throw e;
  }
  const h = createHash("sha256");
  if (s.isSymbolicLink()) {
    h.update(await readlink(target));
    return `link:${h.digest("hex")}`;
  }
  if (s.isFile()) {
    h.update(await readFile(target));
    return `file:${s.ino}:${s.size}:${s.mtimeMs}:${h.digest("hex")}`;
  }
  if (s.isDirectory()) {
    for (const n of (await readdir(target)).sort()) {
      h.update(n);
      h.update(await fingerprint(path.join(target, n)));
    }
    return `dir:${s.ino}:${s.mtimeMs}:${s.nlink}:${h.digest("hex")}`;
  }
  return `other:${s.size}`;
}
