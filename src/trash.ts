import { lstat, readdir, readFile, rename, mkdir, realpath, readlink } from "node:fs/promises";
import path from "node:path";
import { createHash } from "node:crypto";
import { execFileSync } from "node:child_process";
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
  const trashRoot = process.env.UNCAMP_TRASH_ROOT;
  if (trashRoot) {
    await mkdir(trashRoot, { recursive: true });
    let destination = path.join(trashRoot, path.basename(absolute));
    let suffix = 0;
    while ((await fingerprint(destination)) !== "missing") {
      destination = `${path.join(trashRoot, path.basename(absolute))}-${Date.now()}-${++suffix}`;
    }
    await rename(absolute, destination);
    return destination;
  }
  if (process.platform !== "darwin") throw new TrashError("UNCAMP_TRASH_ROOT is required outside macOS");
  const result = spawnSync("swift", ["-", absolute], { input: SWIFT_TRASH_SCRIPT, encoding: "utf8" });
  if (result.status !== 0 || !result.stdout.trim()) throw new TrashError(result.stderr || "Trash move failed");
  return result.stdout.trim();
}
const neverPrefixes = [
  "/System",
  "/usr",
  "/bin",
  "/sbin",
  "/Library",
  "/private/var/db",
  "/Applications",
  "/opt/homebrew",
];
const homeSuffixes = [
  "/Documents",
  "/Pictures",
  "/Movies",
  "/Music",
  "/Library/Mail",
  "/.ssh",
  "/.gnupg",
  "/.aws",
  "/.config/gcloud",
];
export function isUncampState(target: string) {
  return path.resolve(target).split(path.sep).includes(".uncamp");
}
export async function isUncampTmp(target: string, root: string) {
  const lexicalRoot = path.resolve(root),
    lexicalTmp = path.join(lexicalRoot, ".uncamp", "tmp"),
    raw = path.resolve(target);
  if (raw === lexicalTmp || !raw.startsWith(lexicalTmp + path.sep)) return false;
  let base: string;
  try {
    base = await realpath(path.resolve(root));
  } catch {
    return false;
  }
  const tmp = path.join(base, ".uncamp", "tmp");
  try {
    const realTmp = await realpath(tmp),
      realTarget = await realpath(raw),
      expectedTarget = path.join(realTmp, path.relative(lexicalTmp, raw));
    return realTmp === tmp && realTarget === expectedTarget;
  } catch {
    return false;
  }
}
export function isNeverDelete(target: string, neverTouch: string[] = []) {
  const p = path.resolve(target),
    home = path.resolve(process.env.HOME || "~");
  if (
    p === "/" ||
    p === home ||
    neverPrefixes.some((x) => p === x || p.startsWith(x + path.sep)) ||
    homeSuffixes.some((x) => p === home + x || p.startsWith(home + x + path.sep))
  )
    return true;
  const name = path.basename(p);
  if (
    name === ".env" ||
    name.endsWith(".env") ||
    name.startsWith("id_") ||
    ["credentials", "credentials.json"].includes(name)
  )
    return true;
  return neverTouch.some((x) => p === path.resolve(x) || p.startsWith(path.resolve(x) + path.sep));
}
export async function fingerprint(target: string): Promise<string> {
  let s;
  try {
    s = await lstat(target);
  } catch {
    return "missing";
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
export async function moveToTrash(
  root: string,
  relative: string,
  expected: string,
  opts: {
    consent?: string[];
    mode?: string;
    enforceGitGuards?: boolean;
    allowUncampRecords?: boolean;
    neverTouch?: string[];
  } = {},
) {
  const base = path.resolve(root),
    target = path.resolve(base, relative);
  if ((opts.consent ?? [relative]).includes(relative) === false)
    throw new TrashError(`explicit user approval required for exact retirement: ${relative}`);
  if (!target.startsWith(base + path.sep)) throw new TrashError(`outside-selected-project: ${relative}`);
  if (target === base) throw new TrashError("refusing to move the project root");
  const inTmp = await isUncampTmp(target, base);
  if (
    isUncampState(target) &&
    !inTmp &&
    !(opts.allowUncampRecords && target.startsWith(path.join(base, ".uncamp", "memory") + path.sep))
  )
    throw new TrashError(`uncamp-state: ${relative}`);
  if (isNeverDelete(target, opts.neverTouch)) throw new TrashError(`never-delete: ${relative}`);
  const fp = await fingerprint(target);
  if (fp === "missing") throw new TrashError(`missing: ${relative}`);
  if (fp !== expected) throw new TrashError(`fingerprint-mismatch: ${relative}`);
  if (opts.enforceGitGuards !== false) {
    try {
      execFileSync("git", ["-C", base, "ls-files", "--error-unmatch", "--", path.relative(base, target)], {
        stdio: "ignore",
      });
      throw new TrashError(`tracked-or-dirty-source: ${relative}`);
    } catch (e: any) {
      if (e instanceof TrashError) throw e;
    }
  }
  if (opts.mode === "record_only")
    throw new TrashError("record-only: project mode forbids Trash; record Item/Actions only");
  const { isSuppressed } = await import("./preferences.js");
  if (await isSuppressed(base, { location: target })) throw new TrashError(`suppressed: ${relative}`);
  if ((await fingerprint(target)) !== expected) throw new TrashError(`fingerprint-mismatch: ${relative}`);
  const trashRoot = process.env.UNCAMP_TRASH_ROOT;
  if (trashRoot) {
    await mkdir(trashRoot, { recursive: true });
    let dest = path.join(trashRoot, path.basename(target)),
      n = 0;
    while ((await fingerprint(dest)) !== "missing")
      dest = `${path.join(trashRoot, path.basename(target))}-${Date.now()}-${++n}`;
    await rename(target, dest);
    return dest;
  }
  if (process.platform === "darwin") {
    const r = spawnSync("swift", ["-", target], { input: SWIFT_TRASH_SCRIPT, encoding: "utf8" });
    if (r.status !== 0) throw new TrashError(r.stderr || "Trash move failed");
    return r.stdout.trim();
  }
  throw new TrashError("UNCAMP_TRASH_ROOT is required outside macOS");
}
export async function moveMemoryNoteToTrash(root: string, file: string) {
  const memory = path.join(path.resolve(root), ".uncamp", "memory"),
    target = path.resolve(file);
  if (path.dirname(target) !== memory || !target.endsWith(".md"))
    throw new TrashError("memory note path is outside this project memory directory");
  const fp = await fingerprint(target);
  if (fp === "missing") throw new TrashError("memory note is missing");
  const trashRoot = process.env.UNCAMP_TRASH_ROOT;
  if (trashRoot) {
    await mkdir(trashRoot, { recursive: true });
    let dest = path.join(trashRoot, path.basename(target)),
      n = 0;
    while ((await fingerprint(dest)) !== "missing")
      dest = `${path.join(trashRoot, path.basename(target))}-${Date.now()}-${++n}`;
    if ((await fingerprint(target)) !== fp) throw new TrashError("fingerprint-mismatch: memory note");
    await rename(target, dest);
    return dest;
  }
  if (process.platform === "darwin") {
    const r = spawnSync("swift", ["-", target], { input: SWIFT_TRASH_SCRIPT, encoding: "utf8" });
    if (r.status !== 0 || !r.stdout.trim()) throw new TrashError(r.stderr || "macOS Trash move failed");
    return r.stdout.trim();
  }
  throw new TrashError("UNCAMP_TRASH_ROOT is required outside macOS");
}
