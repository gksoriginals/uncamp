import { cp, mkdir, readFile, writeFile } from "node:fs/promises";
import path from "node:path";
import { fileURLToPath } from "node:url";
const root = () => path.resolve(path.dirname(fileURLToPath(import.meta.url)), "..", "..");
const start = "<!-- uncamp-rule:start v=2.0 -->",
  end = "<!-- uncamp-rule:end -->";
const ruleBlock = (text: string) => `${start}\n${text.trim()}\n${end}`;
export function normalizeManagedBlocks(text: string, block: string) {
  const re = /<!-- uncamp-rule:start(?: v=[^>]*)? -->[\s\S]*?<!-- uncamp-rule:end -->/g,
    matches = [...text.matchAll(re)];
  if (!matches.length) return `${text.trimEnd()}${text.trim() ? "\n\n" : ""}${block}\n`;
  let out = text.replace(re, (_, ...args) => String(args.at(-2) ?? "")); // replaced below for duplicate-safe order
  let inserted = false;
  out = text.replace(re, () => {
    if (inserted) return "";
    inserted = true;
    return block;
  });
  return out.trimEnd() + "\n";
}
export async function syncRules(check = false) {
  const base = root(),
    source = await readFile(path.join(base, "agent-rules/project-rule.md"), "utf8"),
    block = ruleBlock(source),
    files = [
      "AGENTS.md",
      "CLAUDE.md",
      ".cursor/rules/uncamp.mdc",
      "plugins/uncamp/hosts/rules-src/agents-plugin.md",
      "plugins/uncamp/hosts/rules-src/project-cursor.mdc",
    ];
  const drift: string[] = [];
  for (const rel of files) {
    let expected = block + "\n";
    if (rel.endsWith(".mdc") || rel.endsWith("project-cursor.mdc"))
      expected = `---\ndescription: uncamp session-end workload pointer.\nalwaysApply: true\n---\n\n${block}\n`;
    let current = "";
    try {
      current = await readFile(path.join(base, rel), "utf8");
    } catch {}
    if (rel === "AGENTS.md" || rel === "CLAUDE.md" || rel === ".cursor/rules/uncamp.mdc") {
      const managed = normalizeManagedBlocks(current, block);
      expected =
        rel.endsWith(".mdc") && !managed.startsWith("---\n")
          ? `---\ndescription: uncamp session-end workload pointer.\nalwaysApply: true\n---\n\n${managed}`
          : managed;
    }
    if (current !== expected) {
      if (check) drift.push(rel);
      else {
        await mkdir(path.dirname(path.join(base, rel)), { recursive: true });
        await writeFile(path.join(base, rel), expected);
      }
    }
  }
  return drift;
}
export async function syncPlugins(output = path.join(root(), "build", "plugins")) {
  const base = root(),
    skills = ["uncamp", "uncamp-session-end", "uncamp-memory-writer", "uncamp-hygienic-setup"];
  await mkdir(output, { recursive: true });
  const version = JSON.parse(await readFile(path.join(base, "package.json"), "utf8")).version;
  const bundles = [
    ["codex", ".codex-plugin/plugin.json"],
    ["cursor", ".cursor-plugin/plugin.json"],
    ["marketplaces/uncamp", ".claude-plugin/plugin.json"],
  ];
  for (const [folder, meta] of bundles) {
    const dest = path.join(output, folder),
      plugin = path.join(dest, meta);
    await mkdir(path.dirname(plugin), { recursive: true });
    const payload = {
      name: "uncamp",
      version,
      description: "uncamp: project resource memory and safe workload lifecycle for coding agents.",
    };
    // Cursor loads the plugin's rule only when the manifest points at its rules folder.
    const manifest = folder === "cursor" ? { ...payload, displayName: "uncamp", rules: "./rules" } : payload;
    await writeFile(plugin, JSON.stringify(manifest, null, 2) + "\n");
    for (const s of skills)
      await cp(path.join(base, "skills", s), path.join(dest, "skills", s), { recursive: true, force: true });
    if (folder === "cursor") {
      const rule = await readFile(path.join(base, "plugins/uncamp/hosts/rules-src/project-cursor.mdc"), "utf8");
      await mkdir(path.join(dest, "rules"), { recursive: true });
      await writeFile(path.join(dest, "rules/uncamp.mdc"), rule);
    }
    if (folder === "marketplaces/uncamp") {
      await mkdir(path.join(dest, ".claude-plugin"), { recursive: true });
      await mkdir(path.join(dest, ".codex-plugin"), { recursive: true });
      await writeFile(path.join(dest, ".codex-plugin/plugin.json"), JSON.stringify(payload, null, 2) + "\n");
      await writeFile(
        path.join(dest, ".claude-plugin/marketplace.json"),
        JSON.stringify(
          {
            name: "uncamp-local",
            owner: { name: "uncamp" },
            plugins: [{ name: "uncamp", source: "./", version }],
            metadata: { description: "uncamp for Claude Code" },
          },
          null,
          2,
        ) + "\n",
      );
    }
  }
  return output;
}
if (process.argv[1] && path.resolve(process.argv[1]) === fileURLToPath(import.meta.url)) {
  const check = process.argv.includes("--check");
  const drift = await syncRules(check);
  if (drift.length) {
    console.error(drift.map((x) => `${x}: managed uncamp rule is stale`).join("\n"));
    process.exitCode = 1;
  } else if (!check) await syncRules(false);
}
