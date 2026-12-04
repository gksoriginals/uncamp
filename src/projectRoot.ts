import { readFile, stat } from "node:fs/promises";
import { realpathSync, existsSync, readdirSync, statSync } from "node:fs";
import path from "node:path";
import { execFileSync } from "node:child_process";
import { atomicWriteText, dumpFrontmatter, loadFrontmatter, SchemaError, withFileLock } from "./core.js";
const home = () => process.env.UNCAMP_HOME || path.join(process.env.HOME || process.env.USERPROFILE || ".", ".uncamp");
export const defaultIndexPath = (root = home()) => path.join(root, "index.md");
export function isEphemeralRoot(input: string) {
  let resolved = path.resolve(input);
  if (resolved.startsWith("/private/var/folders/"))
    resolved = resolved.replace(/^\/private\/var\/folders\//, "/var/folders/");
  return ["/tmp", "/private/tmp", "/var/folders"].some(
    (prefix) => resolved === prefix || resolved.startsWith(prefix + path.sep),
  );
}
export async function loadIndex(file = defaultIndexPath()): Promise<any> {
  try {
    const text = await readFile(file, "utf8");
    if (file.endsWith(".json") || text.trimStart().startsWith("{")) return JSON.parse(text);
    const [meta, body] = loadFrontmatter(text);
    let projects = meta.projects;
    if (!projects) {
      const m = body.match(/```json\s*([\s\S]*?)```/);
      projects = m ? JSON.parse(m[1]) : [];
    }
    return { schema_version: Number(meta.schema_version || 1), projects };
  } catch (e: any) {
    if (e?.code === "ENOENT") return { schema_version: 1, projects: [] };
    throw e;
  }
}
export async function upsertProject(
  file: string,
  args: {
    project_id: string;
    memory_dir: string;
    display_name?: string;
    roots: string[];
    opt_out?: boolean;
    allowEphemeral?: boolean;
  },
) {
  if (
    !args.allowEphemeral &&
    args.roots.length &&
    args.roots.every(isEphemeralRoot) &&
    path.resolve(file) === path.resolve(defaultIndexPath())
  )
    return loadIndex(file);
  return withFileLock(file, async () => {
    const doc = await loadIndex(file),
      memory = path.resolve(args.memory_dir),
      roots = args.roots.map((p) => path.resolve(p));
    const next = {
      id: args.project_id,
      display_name: args.display_name || path.basename(args.roots[0] || args.project_id),
      roots,
      memory_dir: memory,
      memory_log: memory,
      opt_out: !!args.opt_out,
      updated_at: new Date().toISOString(),
    };
    const rows = [...(doc.projects || [])];
    const i = rows.findIndex((r: any) => r.id === args.project_id);
    if (i >= 0) rows[i] = { ...rows[i], ...next };
    else rows.push(next);
    const key = (r: any) =>
        (r.roots ?? [])
          .map((p: string) => path.resolve(p))
          .sort()
          .join("\0"),
      ownKey = key(next),
      dups = rows.filter((r: any) => r.id !== args.project_id && key(r) === ownKey);
    if (dups.length) {
      let merged: any = { ...dups[0], ...next };
      for (const d of dups)
        for (const [k, v] of Object.entries(d))
          if (
            !["id", "display_name", "roots", "memory_dir", "memory_log", "opt_out", "updated_at"].includes(k) &&
            merged[k] === undefined
          )
            merged[k] = v;
      const grouped = [...dups, rows.find((r: any) => r.id === args.project_id)].filter(Boolean),
        first = Math.min(...grouped.map((d) => rows.indexOf(d)));
      const filtered = rows.filter((r) => !grouped.includes(r));
      filtered.splice(Math.min(first, filtered.length), 0, merged);
      rows.splice(0, rows.length, ...filtered);
    }
    const meta = { schema_version: 1, projects: rows };
    const body =
      `uncamp project index. Skills maintain this file. The app reads it; Home does not call a model to open.\n\n` +
      `\`\`\`json\n${JSON.stringify(rows, null, 2)}\n\`\`\`\n`;
    await atomicWriteText(file, dumpFrontmatter(meta, body));
    return { schema_version: 1, projects: rows };
  });
}
export async function removeProject(file: string, root: string) {
  return withFileLock(file, async () => {
    const doc = await loadIndex(file),
      resolved = path.resolve(root),
      rows = (doc.projects ?? []).filter(
        (x: any) => !(x.roots ?? []).some((p: string) => path.resolve(p) === resolved),
      );
    const meta = { schema_version: 1, projects: rows },
      body =
        `uncamp project index. Skills maintain this file.\n\n` +
        `\`\`\`json\n${JSON.stringify(rows, null, 2)}\n\`\`\`\n`;
    await atomicWriteText(file, dumpFrontmatter(meta, body));
    return { schema_version: 1, projects: rows };
  });
}
export function isProjectUncampDir(candidate: string) {
  const root = path.resolve(candidate),
    state = path.join(root, ".uncamp");
  try {
    if (realpathSync(state) === realpathSync(path.join(process.env.HOME || "~", ".uncamp"))) return false;
  } catch {}
  if (["preferences.json", "opt-out", "suppressed-items.json"].some((name) => existsSync(path.join(state, name))))
    return true;
  for (const name of ["hooks", "memory"]) {
    const p = path.join(state, name);
    try {
      if (readdirSync(p).length > 0) return true;
    } catch {}
  }
  return existsSync(path.join(state, "memory.jsonl")) && statSync(path.join(state, "memory.jsonl")).size > 0;
}
export function primaryWorktreePath(repo: string): string | undefined {
  try {
    const out = execFileSync("git", ["-C", path.resolve(repo), "worktree", "list", "--porcelain"], {
      encoding: "utf8",
    });
    const first = out.split("\n").find((x) => x.startsWith("worktree "));
    return first ? path.resolve(first.slice(9)) : undefined;
  } catch {
    return undefined;
  }
}
export function uncampProjectRoot(start = process.cwd()): string {
  let cur = path.resolve(start);
  while (cur !== path.dirname(cur)) {
    if (isProjectUncampDir(cur)) return cur;
    cur = path.dirname(cur);
  }
  try {
    const top = realpathSync(
        execFileSync("git", ["-C", path.resolve(start), "rev-parse", "--show-toplevel"], {
          encoding: "utf8",
          stdio: ["ignore", "pipe", "ignore"],
        }).trim(),
      ),
      primary = primaryWorktreePath(top);
    if (primary && isProjectUncampDir(primary)) return primary;
    return primary || top;
  } catch {
    return path.resolve(start);
  }
}
export function isOptedOut(projectRoot: string) {
  return existsSync(path.join(uncampProjectRoot(projectRoot), ".uncamp", "opt-out"));
}
export async function projectInIndex(projectRoot: string, indexFile = defaultIndexPath()) {
  const root = uncampProjectRoot(projectRoot);
  const doc = await loadIndex(indexFile);
  return (doc.projects ?? []).some(
    (row: any) =>
      !row.opt_out &&
      (row.roots ?? []).some((entry: string) => path.resolve(entry) === root || uncampProjectRoot(entry) === root),
  );
}
export async function isLocallyConfigured(projectRoot: string) {
  const file = path.join(uncampProjectRoot(projectRoot), ".uncamp", "preferences.json");
  try {
    return JSON.parse(await readFile(file, "utf8")).configured !== false;
  } catch {
    return false;
  }
}
export async function skillsMayAct(projectRoot: string, indexFile = defaultIndexPath()) {
  const root = uncampProjectRoot(projectRoot);
  if (isOptedOut(root)) return false;
  return (await isLocallyConfigured(root)) || (await projectInIndex(root, indexFile));
}
export async function configuredProject(input: string): Promise<{ root: string; entry: any; memory: string }> {
  const root = path.resolve(input);
  const p = path.join(root, ".uncamp", "preferences.json");
  let d: any;
  try {
    d = JSON.parse(await readFile(p, "utf8"));
  } catch {
    throw new SchemaError(`project is not configured: ${root}`);
  }
  if (d.configured === false) throw new SchemaError(`project is not configured: ${root}`);
  return { root, entry: { id: path.basename(root), roots: [root] }, memory: path.join(root, ".uncamp", "memory") };
}
export async function projectRegister(input: string) {
  let root = path.resolve(input);
  try {
    root = realpathSync(root);
    await stat(root);
  } catch {
    throw new SchemaError(`project path does not exist: ${root}`);
  }
  let id: string;
  try {
    id = realpathSync(execFileSync("git", ["-C", root, "rev-parse", "--show-toplevel"], { encoding: "utf8" }).trim());
  } catch {
    id = root;
  }
  const idx = defaultIndexPath();
  return upsertProject(idx, {
    project_id: path.basename(id),
    display_name: path.basename(root),
    roots: [root],
    memory_dir: path.join(root, ".uncamp", "memory"),
    allowEphemeral: true,
  });
}
