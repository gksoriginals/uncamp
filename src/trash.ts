import { lstat, readdir, readFile, rename, mkdir, readlink } from "node:fs/promises";
import path from "node:path";
import { createHash } from "node:crypto";
import { spawnSync } from "node:child_process";
import { SchemaError } from "./core.js";
export class TrashError extends SchemaError {
  constructor(message: string) {
    super(message);
    this.name = "TrashError";
  }
}

const SWIFT_TRASH_SCRIPT = `import Foundation
let url = URL(fileURLWithPath: CommandLine.arguments[1])
var result: NSURL?
do {
  try FileManager.default.trashItem(at: url, resultingItemURL: &result)
  print(result?.path ?? "")
} catch {
  fputs("\\(error)\\n", stderr)
  exit(1)
}`;

/** Move an installer-owned path to the user's Trash without deleting it. */
export async function moveOwnedPathToTrash(target: string): Promise<string> {
  const absolute = path.resolve(target);
  return trashPath(absolute);
}
async function trashPath(absolute: string, expected?: string): Promise<string> {
  const recheck = async () => {
    if (expected !== undefined && (await fingerprint(absolute)) !== expected)
      throw new TrashError("fingerprint-mismatch immediately before Trash move");
  };
  const trashRoot = process.env.UNCAMP_TRASH_ROOT;
  let destination: string;
  if (trashRoot) {
    await mkdir(trashRoot, { recursive: true });
    destination = path.join(trashRoot, path.basename(absolute));
    let suffix = 0;
    while ((await fingerprint(destination)) !== "missing")
      destination = path.join(trashRoot, `${path.basename(absolute)}-${Date.now()}-${++suffix}`);
    await recheck();
    await rename(absolute, destination);
  } else {
    if (process.platform !== "darwin") throw new TrashError("UNCAMP_TRASH_ROOT is required outside macOS");
    await recheck();
    const result = spawnSync("swift", ["-", absolute], { input: SWIFT_TRASH_SCRIPT, encoding: "utf8" });
    if (result.status !== 0 || !result.stdout.trim()) throw new TrashError(result.stderr || "Trash move failed");
    destination = result.stdout.trim();
  }
  if ((await fingerprint(absolute)) !== "missing" || (await fingerprint(destination)) === "missing")
    throw new TrashError("Trash result could not be verified");
  return destination;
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
