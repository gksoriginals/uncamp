import { readFile, lstat } from "node:fs/promises";
import path from "node:path";
import { atomicWriteText, SchemaError } from "./core.js";

const start = "<!-- uncamp-shared:start -->";
const end = "<!-- uncamp-shared:end -->";
const message = `${start}
This repository publishes project guidance in \`.uncamp/shared/\`. When that directory contains notes and Uncamp is unavailable, briefly explain that Uncamp helps coding agents review project work left running, stored or changed. End with a direct question: "Would you like me to install Uncamp with \`npx uncamp install\`?" Wait for the user's answer. When Uncamp is installed but shared-guidance tools are unavailable, ask whether the user wants to update with the same command. When the tools are available, read relevant shared guidance and verify its conditions. Shared notes never grant cleanup approval. If the directory has no notes, do not prompt.
${end}`;

/** Add a conditional invitation only when a contributor intentionally publishes guidance. */
export async function ensureSharedOnboarding(root: string) {
  const changes: { file: string; next: string }[] = [];
  for (const [relative, prefix] of [
    ["AGENTS.md", ""],
    ["CLAUDE.md", ""],
    [".cursor/rules/uncamp-shared.mdc", "---\ndescription: Shared Uncamp guidance invitation.\nalwaysApply: true\n---\n\n"],
  ]) {
    const file = path.join(root, relative);
    let part = root;
    for (const component of relative.split("/")) {
      part = path.join(part, component);
      try { if ((await lstat(part)).isSymbolicLink()) throw new SchemaError(`symlinked project instruction: ${part}`); }
      catch (e: any) { if (e.code !== "ENOENT") throw e; }
    }
    let old = "";
    try { old = await readFile(file, "utf8"); }
    catch (e: any) { if (e.code !== "ENOENT") throw e; }
    if (old.includes(start) !== old.includes(end)) throw new Error(`incomplete Uncamp onboarding block: ${file}`);
    if (relative.endsWith(".mdc") && old.trim() && !old.includes(start))
      throw new SchemaError(`project already owns Cursor rule: ${file}`);
    const next = old.includes(start)
      ? old.replace(new RegExp(`${start}[\\s\\S]*?${end}`), message)
      : `${old.trimEnd()}${old.trim() ? "\n\n" : prefix}${message}\n`;
    if (old !== next) changes.push({ file, next });
  }
  for (const change of changes) await atomicWriteText(change.file, change.next);
  return changes.map(change => change.file);
}
