import test from "node:test";
import assert from "node:assert/strict";
import { readFile } from "node:fs/promises";
import { runLifecycleHook } from "../lifecycleHooks.js";
import { generatedFiles } from "../scripts/sync.js";

test("session start provides the host conversation ID without deciding task boundaries", () => {
  const result = runLifecycleHook("portable", { session_id: "claude-session-123" });
  assert.match(JSON.stringify(result), /claude-session-123/);
  assert.deepEqual(runLifecycleHook("claude", {}), {});
});

test("generated host hooks do not run on every assistant response", async () => {
  const files = await generatedFiles();
  const claude = JSON.parse(files.get("plugin/hooks/hooks.json")!);
  const cursor = JSON.parse(files.get("plugin/hooks/cursor-hooks.json")!);
  assert.deepEqual(Object.keys(claude.hooks), ["SessionStart"]);
  assert.deepEqual(Object.keys(cursor.hooks), ["sessionStart"]);
  assert.doesNotMatch(files.get("plugin/hooks/uncamp-lifecycle.mjs")!, /Before ending, complete this task's Uncamp review/);
});

test("agent guidance assigns task-boundary judgment to the agent", async () => {
  const rule = await readFile(new URL("../../rules/project-rule.md", import.meta.url), "utf8");
  const skill = await readFile(new URL("../../plugin/skills/uncamp-session-end/SKILL.md", import.meta.url), "utf8");
  assert.match(rule, /Use your judgment to identify when the user's objective is complete/);
  assert.match(rule, /not by itself task completion/);
  assert.match(skill, /Use the conversation to distinguish completion from progress updates/);
  assert.match(skill, /Do not run a new review just because another assistant response is ending/);
});
