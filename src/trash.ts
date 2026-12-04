import { lstat, readdir, readFile, rename, mkdir, realpath, readlink } from "node:fs/promises";
import path from "node:path";
import { existsSync } from "node:fs";
import { createHash } from "node:crypto";
import { execFileSync } from "node:child_process";
import { spawnSync } from "node:child_process";
import { SchemaError, statePath, canonicalPath } from "./core.js";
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
  const p = canonicalPath(target),
    home = canonicalPath(process.env.HOME || "~");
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
  return neverTouch.some((x) => p === canonicalPath(x) || p.startsWith(canonicalPath(x) + path.sep));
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
/** Checks are shared by ordinary files and explicitly authorized memory retirement. */
export async function moveToTrash(
  root: string,
  relative: string,
  expected: string,
  opts: { consent?: string[]; neverTouch?: string[]; allowMemory?: boolean; stateRoot?: string } = {},
) {
  const base = await realpath(root),
    target = path.resolve(base, relative);
  if (!opts.consent?.includes(relative))
    throw new TrashError(`explicit user approval required for exact retirement: ${relative}`);
  if (!target.startsWith(base + path.sep)) throw new TrashError(`outside-selected-project: ${relative}`);
  const memory = path.join(base, ".uncamp", "memory"),
    relMemory = path.relative(memory, target);
  const memoryTarget =
    target === memory ||
    (path.dirname(target) === memory && /^[a-z0-9][a-z0-9-]{0,79}\.md$/.test(path.basename(target))) ||
    /^\.history\/[a-z0-9][a-z0-9-]{0,79}\.md$/.test(relMemory);
  const inTmp = await isUncampTmp(target, base);
  if (isUncampState(target) && !inTmp) {
    if (!opts.allowMemory || !memoryTarget) throw new TrashError(`uncamp-state: ${relative}`);
    await statePath(base, ...path.relative(path.join(base, ".uncamp"), target).split(path.sep));
  }
  // Parent symlinks can redirect a lexical project path into protected or unrelated state.
  const physicalParent = await realpath(path.dirname(target));
  if (physicalParent !== path.dirname(target)) throw new TrashError("symlinked parent: refusing ambiguous retirement");
  if (isNeverDelete(target, opts.neverTouch)) throw new TrashError(`never-delete: ${relative}`);
  const fp = await fingerprint(target);
  if (fp === "missing") throw new TrashError(`missing: ${relative}`);
  if (fp !== expected) throw new TrashError(`fingerprint-mismatch: ${relative}`);
  try {
    const tracked = execFileSync("git", ["-C", base, "ls-files", "--", path.relative(base, target)], {
      encoding: "utf8",
      stdio: ["ignore", "pipe", "ignore"],
    });
    if (tracked.trim()) throw new TrashError(`tracked-or-dirty-source: ${relative}`);
  } catch (e: any) {
    if (e instanceof TrashError) throw e;
    if (existsSync(path.join(base, ".git")))
      throw new TrashError("cannot verify git tracking; leave the target untouched");
  }
  const { isSuppressed } = await import("./preferences.js");
  if (await isSuppressed(opts.stateRoot ?? base, { location: target })) throw new TrashError(`suppressed: ${relative}`);
  if ((await fingerprint(target)) !== expected) throw new TrashError(`fingerprint-mismatch: ${relative}`);
  return trashPath(target, expected);
}
