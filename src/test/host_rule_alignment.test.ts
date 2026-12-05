import test from "node:test";
import assert from "node:assert/strict";
import { readFile } from "node:fs/promises";
import path from "node:path";
import { SKILLS, normalizeManagedBlocks, sync, validateSkills } from "../scripts/sync.js";

const root = path.resolve(process.cwd());
const read = (rel: string) => readFile(path.join(root, rel), "utf8");
const managed = (text: string) =>
  [...text.matchAll(/<!-- uncamp-rule:start(?: v=[^>]*)? -->([\s\S]*?)<!-- uncamp-rule:end -->/g)].map((m) =>
    m[1]!.trim(),
  );

test("committed plugin package, marketplaces and rule blocks match their sources", async () => {
  assert.deepEqual(await sync(true), []);
  assert.deepEqual(await validateSkills(), []);
  const canonical = (await read("rules/project-rule.md")).trim();
  for (const rel of ["plugin/rules/uncamp.mdc", ".cursor/rules/uncamp.mdc", "AGENTS.md", "CLAUDE.md"])
    assert.deepEqual(managed(await read(rel)), [canonical], rel);
});

test("plugin skills have the required folders, names and frontmatter", async () => {
  assert.deepEqual(await validateSkills(), []);
  for (const skill of SKILLS) {
    const text = await read(`plugin/skills/${skill}/SKILL.md`);
    const fence = text.match(/^---\n([\s\S]*?)\n---(?:\n|$)/);
    assert.ok(fence, skill);
    assert.match(fence[1]!, new RegExp(`^name: ${skill}$`, "m"));
    assert.match(fence[1]!, /^description: \S/m);
  }
});

test("plugin manifests carry the package version and point at the shared folders", async () => {
  const { version } = JSON.parse(await read("package.json"));
  const claude = JSON.parse(await read("plugin/.claude-plugin/plugin.json"));
  const codex = JSON.parse(await read("plugin/.codex-plugin/plugin.json"));
  const cursor = JSON.parse(await read("plugin/.cursor-plugin/plugin.json"));
  for (const manifest of [claude, codex, cursor]) {
    assert.equal(manifest.name, "uncamp");
    assert.equal(manifest.version, version);
  }
  assert.equal(codex.skills, "./skills/");
  assert.equal(codex.mcpServers, "./.mcp.json");
  assert.equal(cursor.rules, "./rules");
  assert.equal(cursor.mcpServers, "./mcp.json");
  for (const rel of ["plugin/.mcp.json", "plugin/mcp.json"])
    assert.deepEqual(JSON.parse(await read(rel)).mcpServers.uncamp, {
      command: "npx",
      args: ["-y", `uncamp@${version}`, "mcp"],
    });
  const claudeMarket = JSON.parse(await read(".claude-plugin/marketplace.json"));
  assert.equal(claudeMarket.plugins[0].source, "./plugin");
  const codexMarket = JSON.parse(await read(".agents/plugins/marketplace.json"));
  assert.deepEqual(codexMarket.plugins[0].source, { source: "local", path: "./plugin" });
});

test("managed rule normalization collapses duplicates and preserves surrounding text", () => {
  const block = "<!-- uncamp-rule:start v=2.0 -->\nCanonical policy\n<!-- uncamp-rule:end -->";
  const result = normalizeManagedBlocks(`# Project\n\n${block}\n\n${block}\n`, block);
  assert.equal((result.match(/<!-- uncamp-rule:start/g) ?? []).length, 1);
  assert.match(result, /# Project/);
  assert.match(result, /Canonical policy/);
});

test("generated project surfaces and session-end skill retain safety boundaries", async () => {
  const canonical = (await read("rules/project-rule.md")).trim();
  assert.equal(canonical.split("\n").length, 1);
  assert.match(canonical, /before your final answer/);
  assert.match(canonical, /uncamp-session-end/);
  const skill = await read("plugin/skills/uncamp-session-end/SKILL.md");
  for (const phrase of [
    "Leave active, shared, unrelated, protected and uncertain resources untouched",
    "explicit approval for the exact path",
    "Trash",
    "A URL/status request or a request to show it running during work does not authorize keeping it afterwards",
    "explicit",
  ])
    assert.match(skill, new RegExp(phrase.replace(/[.*+?^${}()|[\]\\]/g, "\\$&")));
});
