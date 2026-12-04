import { readFile } from "node:fs/promises";
import { realpathSync, existsSync } from "node:fs";
import path from "node:path";
import { execFileSync } from "node:child_process";
import { SchemaError, statePath } from "./core.js";

export function primaryWorktreePath(repo: string): string | undefined {
  try {
    const out = execFileSync("git", ["-C", repo, "worktree", "list", "--porcelain"], {
      encoding: "utf8",
      stdio: ["ignore", "pipe", "ignore"],
    });
    const first = out.split("\n").find((x) => x.startsWith("worktree "));
    return first ? realpathSync(first.slice(9)) : undefined;
  } catch {
    return undefined;
  }
}
export function isProjectUncampDir(root: string) {
  return ["preferences.json", "opt-out"].some((name) => existsSync(path.join(root, ".uncamp", name)));
}
/** All project operations share this resolution, including linked worktrees. */
export function uncampProjectRoot(input = process.cwd()): string {
  const start = realpathSync(path.resolve(input));
  try {
    const top = realpathSync(
      execFileSync("git", ["-C", start, "rev-parse", "--show-toplevel"], {
        encoding: "utf8",
        stdio: ["ignore", "pipe", "ignore"],
      }).trim(),
    );
    return primaryWorktreePath(top) ?? top;
  } catch {
    let cur = start;
    while (cur !== path.dirname(cur)) {
      if (isProjectUncampDir(cur)) return cur;
      cur = path.dirname(cur);
    }
    return start;
  }
}
export async function projectRoot(input: string) {
  const root = uncampProjectRoot(input);
  await statePath(root);
  if (existsSync(path.join(root, ".uncamp", "opt-out"))) throw new SchemaError(`project opted out: ${root}`);
  return root;
}
export async function configuredProject(input: string): Promise<string> {
  const root = await projectRoot(input);
  let prefs;
  try {
    prefs = JSON.parse(await readFile(await statePath(root, "preferences.json"), "utf8"));
  } catch {
    throw new SchemaError(`project is not configured: ${root}`);
  }
  if (prefs.configured !== true) throw new SchemaError(`project is not configured: ${root}`);
  return root;
}
