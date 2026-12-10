import test from "node:test";
import assert from "node:assert/strict";
import { mkdtemp, mkdir, readFile, writeFile, rm } from "node:fs/promises";
import os from "node:os";
import path from "node:path";
import { runLifecycleHook } from "../lifecycleHooks.js";
import { generatedFiles } from "../scripts/sync.js";

test("session start provides the host conversation ID without deciding task boundaries", async () => {
  const oldDisable = process.env.UNCAMP_DISABLE_UPDATE_CHECK;
  process.env.UNCAMP_DISABLE_UPDATE_CHECK = "1";
  try {
    const result = await runLifecycleHook("portable", { session_id: "claude-session-123" });
    assert.match(JSON.stringify(result), /claude-session-123/);
    assert.deepEqual(await runLifecycleHook("claude", {}), {});
  } finally {
    oldDisable === undefined ? delete process.env.UNCAMP_DISABLE_UPDATE_CHECK : (process.env.UNCAMP_DISABLE_UPDATE_CHECK = oldDisable);
  }
});

test("update check failure is silent and can be disabled", async (t) => {
  const root = await mkdtemp(path.join(os.tmpdir(), "uncamp-update-offline-"));
  const oldHome = process.env.UNCAMP_HOME;
  const oldDisable = process.env.UNCAMP_DISABLE_UPDATE_CHECK;
  const oldFetch = globalThis.fetch;
  process.env.UNCAMP_HOME = root;
  let calls = 0;
  globalThis.fetch = (async () => { calls++; throw new Error("offline"); }) as typeof fetch;
  t.after(async () => {
    globalThis.fetch = oldFetch;
    oldHome === undefined ? delete process.env.UNCAMP_HOME : (process.env.UNCAMP_HOME = oldHome);
    oldDisable === undefined ? delete process.env.UNCAMP_DISABLE_UPDATE_CHECK : (process.env.UNCAMP_DISABLE_UPDATE_CHECK = oldDisable);
    await rm(root, { recursive: true, force: true });
  });

  const result = JSON.stringify(await runLifecycleHook("claude", { session_id: "offline" }));
  assert.match(result, /offline/);
  assert.doesNotMatch(result, /newer uncamp version/);
  const cachedFailure = JSON.parse(await readFile(path.join(root, "update-check.json"), "utf8"));
  assert.equal(cachedFailure.latest_version, undefined);
  assert.equal(cachedFailure.checked_at > 0, true);
  await runLifecycleHook("claude", { session_id: "offline-again" });
  assert.equal(calls, 1, "failed registry checks are cached for a day too");

  process.env.UNCAMP_DISABLE_UPDATE_CHECK = "1";
  globalThis.fetch = (async () => { throw new Error("should not be called"); }) as typeof fetch;
  await runLifecycleHook("cursor", { conversation_id: "disabled" });
  assert.equal(calls, 1);
});

test("session start checks the registry once per day and only nudges about newer versions", async (t) => {
  const root = await mkdtemp(path.join(os.tmpdir(), "uncamp-update-hook-"));
  const oldHome = process.env.UNCAMP_HOME;
  const oldDisable = process.env.UNCAMP_DISABLE_UPDATE_CHECK;
  const oldFetch = globalThis.fetch;
  process.env.UNCAMP_HOME = root;
  delete process.env.UNCAMP_DISABLE_UPDATE_CHECK;
  let calls = 0;
  globalThis.fetch = (async () => {
    calls++;
    return new Response(JSON.stringify({ version: "99.0.0" }), { status: 200, headers: { "content-type": "application/json" } });
  }) as typeof fetch;
  t.after(async () => {
    globalThis.fetch = oldFetch;
    oldHome === undefined ? delete process.env.UNCAMP_HOME : (process.env.UNCAMP_HOME = oldHome);
    oldDisable === undefined ? delete process.env.UNCAMP_DISABLE_UPDATE_CHECK : (process.env.UNCAMP_DISABLE_UPDATE_CHECK = oldDisable);
    await rm(root, { recursive: true, force: true });
  });

  const first = JSON.stringify(await runLifecycleHook("claude", { session_id: "s1" }));
  assert.match(first, /99\.0\.0/);
  assert.match(first, /npx uncamp install/);
  assert.equal(calls, 1);
  const second = JSON.stringify(await runLifecycleHook("cursor", { conversation_id: "s2" }));
  assert.match(second, /99\.0\.0/);
  assert.equal(calls, 1, "a fresh registry check is skipped while the cache is valid");
  const cached = JSON.parse(await readFile(path.join(root, "update-check.json"), "utf8"));
  assert.equal(cached.latest_version, "99.0.0");
  assert.equal(cached.checked_at > 0, true);
});

test("generated host hooks do not run on every assistant response", async () => {
  const files = await generatedFiles();
  const claude = JSON.parse(files.get("plugin/hooks/hooks.json")!);
  const cursor = JSON.parse(files.get("plugin/hooks/cursor-hooks.json")!);
  assert.deepEqual(Object.keys(claude.hooks), ["SessionStart", "PostToolUse"]);
  assert.deepEqual(Object.keys(cursor.hooks), ["sessionStart", "afterShellExecution"]);
  assert.equal("Stop" in claude.hooks, false);
  assert.equal("stop" in cursor.hooks, false);
  assert.doesNotMatch(files.get("plugin/hooks/uncamp-lifecycle.mjs")!, /Before ending, complete this task's Uncamp review/);
});

test("post-tool hooks passively log structural execution breadcrumbs for configured projects only", async () => {
  const root = await mkdtemp(path.join(os.tmpdir(), "uncamp-hook-"));
  // Unconfigured project: writes nothing.
  runLifecycleHook("portable", { session_id: "s1", cwd: root, tool_name: "Bash", tool_input: { command: "npm run dev", run_in_background: true } }, "post-tool");
  await assert.rejects(readFile(path.join(root, ".uncamp/sessions/s1.activity.jsonl"), "utf8"));

  await mkdir(path.join(root, ".uncamp/sessions"), { recursive: true });
  await writeFile(path.join(root, ".uncamp/preferences.json"), JSON.stringify({ configured: true }));
  // Read-only and uncamp tools are skipped.
  runLifecycleHook("portable", { session_id: "s1", cwd: root, tool_name: "Read", tool_input: { file_path: "README.md" } }, "post-tool");
  runLifecycleHook("portable", { session_id: "s1", cwd: root, tool_name: "mcp__project_resources__review_recorded_resources", tool_input: {} }, "post-tool");
  await assert.rejects(readFile(path.join(root, ".uncamp/sessions/s1.activity.jsonl"), "utf8"));

  // Closed seed follows next_session_id and stores only command_head (no flags, env vars, or URLs).
  await writeFile(path.join(root, ".uncamp/sessions/s1.json"), JSON.stringify({ ended_at: "2026-12-07T10:00:00Z", next_session_id: "s2", resources: [] }));
  runLifecycleHook("portable", {
    session_id: "s1",
    cwd: root,
    tool_name: "Bash",
    tool_input: { command: "API_KEY=secret123 npm run dev --password topsecret https://user:pass@example.com", run_in_background: true },
    tool_response: { task_id: "bg-9" },
  }, "post-tool");
  runLifecycleHook("cursor", { conversation_id: "s1", cwd: root, command: "echo 123456 alice@example.com --token xyz", exit_code: 0 }, "after-shell");
  const lines = (await readFile(path.join(root, ".uncamp/sessions/s2.activity.jsonl"), "utf8")).trim().split("\n").map((l) => JSON.parse(l));
  assert.equal(lines.length, 2);
  assert.equal(lines[0].background, true);
  assert.equal(lines[0].job_id, "bg-9");
  assert.equal(lines[0].command_head, "npm");
  assert.equal("command" in lines[0], false);
  assert.doesNotMatch(JSON.stringify(lines), /secret123|topsecret|user:pass|alice@example\.com|123456|xyz/);
  assert.equal(lines[1].tool, "shell");
  assert.equal(lines[1].command_head, "echo");
  assert.equal(lines[1].exit_code, 0);
});

test("agent guidance assigns task-boundary judgment to the agent", async () => {
  const rule = await readFile(new URL("../../rules/project-rule.md", import.meta.url), "utf8");
  const skill = await readFile(new URL("../../plugin/skills/uncamp-session-end/SKILL.md", import.meta.url), "utf8");
  assert.match(rule, /Use your judgment to identify when the user's objective is complete/);
  assert.match(rule, /not by itself task completion/);
  assert.match(skill, /Use the conversation to distinguish completion from progress updates/);
  assert.match(skill, /Do not run a new review just because another assistant response is ending/);
});
