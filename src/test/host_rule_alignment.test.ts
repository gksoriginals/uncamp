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
  assert.equal(codex.hooks, "./hooks/hooks.json");
  assert.equal(cursor.rules, "./rules");
  assert.equal(cursor.mcpServers, "./mcp.json");
  for (const rel of ["plugin/.mcp.json", "plugin/mcp.json"])
    assert.deepEqual(JSON.parse(await read(rel)).mcpServers.project_resources, {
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
  assert.match(canonical, /before the final answer/i);
  assert.match(canonical, /uncamp-session-end/);
  assert.match(canonical, /whether active or dormant/);
  const skill = await read("plugin/skills/uncamp-session-end/SKILL.md");
  for (const phrase of [
    "recommend the best-supported action with concise evidence in an inline Markdown table",
    "Never use “Your choice” or leave an action unspecified",
    "The user can accept, correct or explicitly say to leave an item as it is",
    "Wait for the user's response before acting on first-use proposals",
    "irreversible native actions require approval naming exact identities",
    "Disk retirement still requires exact-path approval",
    "currently stopped",
    "Discovery produces candidates, not an inventory to copy into MCP",
    "Record a candidate only when its identity matters to a task-specific lifecycle decision",
    "ordinary Git branch refs do not each need records",
    "A keep after the task needs the user's own words",
    "with `resource_id`, `status`, `verification_method` and `evidence`",
    "an agent/task manager saying a task is stopped does not establish that its process exited",
    "link them to their monitored job with `related_resource_ids`",
    "verify the facts that support it",
    "not merely that the directory exists",
  ])
    assert.match(skill, new RegExp(phrase.replace(/[.*+?^${}()|[\]\\]/g, "\\$&")));
});

test("trigger wording scopes cleanup to runtime resources and excludes source-code cleanup", async () => {
  const description = async (skill: string) => {
    const text = await read(`plugin/skills/${skill}/SKILL.md`);
    return text.match(/^description: (.*)$/m)![1]!;
  };
  for (const skill of ["uncamp", "uncamp-session-end"]) {
    const desc = await description(skill);
    assert.match(desc, /runtime resources/, skill);
    assert.match(desc, /Not for source-code cleanup or refactoring\./, skill);
    assert.doesNotMatch(desc, /^(Analyze or clean project resources|.*project analysis\/cleanup request)/, skill);
  }
  const sessionEnd = await read("plugin/skills/uncamp-session-end/SKILL.md");
  assert.match(sessionEnd, /Cleaning up source code, refactoring, removing dead code or deleting unused source files is ordinary coding work, not an uncamp request/);
  const rule = await read("rules/project-rule.md");
  assert.match(rule, /Cleaning up source code, refactoring or removing dead code is not an uncamp request\./);
  const server = await read("src/mcp/server.ts");
  assert.match(server, /not source-code cleanup or refactoring/);
  assert.doesNotMatch(server, /request project analysis\/cleanup/);
});
