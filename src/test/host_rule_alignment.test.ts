import test from "node:test";
import assert from "node:assert/strict";
import { readFile } from "node:fs/promises";
import path from "node:path";
import { normalizeManagedBlocks, syncRules } from "../scripts/sync.js";

const root = path.resolve(process.cwd());
const managed = (text: string) =>
  [...text.matchAll(/<!-- uncamp-rule:start(?: v=[^>]*)? -->([\s\S]*?)<!-- uncamp-rule:end -->/g)].map((m) =>
    m[1]!.trim(),
  );

test("committed generated rule inputs match the canonical project policy", async () => {
  assert.deepEqual(await syncRules(true), []);
  const canonical = (await readFile(path.join(root, "agent-rules/project-rule.md"), "utf8")).trim();
  for (const relative of [
    "plugins/uncamp/hosts/rules-src/agents-plugin.md",
    "plugins/uncamp/hosts/rules-src/project-cursor.mdc",
  ]) {
    assert.deepEqual(managed(await readFile(path.join(root, relative), "utf8")), [canonical]);
  }
});

test("managed rule normalization collapses duplicates and preserves surrounding text", () => {
  const block = "<!-- uncamp-rule:start v=2.0 -->\nCanonical policy\n<!-- uncamp-rule:end -->";
  const result = normalizeManagedBlocks(`# Project\n\n${block}\n\n${block}\n`, block);
  assert.equal((result.match(/<!-- uncamp-rule:start/g) ?? []).length, 1);
  assert.match(result, /# Project/);
  assert.match(result, /Canonical policy/);
});

test("generated project surfaces and session-end skill retain safety boundaries", async () => {
  const canonical = (await readFile(path.join(root, "agent-rules/project-rule.md"), "utf8")).trim();
  assert.equal(canonical.split("\n").length, 1);
  assert.match(canonical, /before your final answer/);
  assert.match(canonical, /uncamp-session-end/);
  const cursor = await readFile(path.join(root, ".cursor/rules/uncamp.mdc"), "utf8");
  assert.deepEqual(managed(cursor), [canonical]);
  const skill = await readFile(path.join(root, "skills/uncamp-session-end/SKILL.md"), "utf8");
  for (const phrase of [
    "Leave pre-existing, shared, and uncertain resources alone",
    "explicit approval for the exact path",
    "Trash",
    "Would retire",
    "Never assume a keep",
    "explicit",
  ])
    assert.match(skill, new RegExp(phrase.replace(/[.*+?^${}()|[\]\\]/g, "\\$&")));
});
