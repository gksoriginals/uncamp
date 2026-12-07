import test from "node:test";
import assert from "node:assert/strict";
import { mkdtemp, mkdir, readFile, writeFile } from "node:fs/promises";
import os from "node:os";
import path from "node:path";
import { needsCurrentTurnReview, runLifecycleHook } from "../lifecycleHooks.js";

const user = (text: string) => ({ type: "user", message: { role: "user", content: [{ type: "text", text }] } });
const tool = (name: string, id: string) => ({ type: "assistant", message: { content: [{ type: "tool_use", id, name, input: {} }] } });
const result = (id: string, content: any, is_error = false) => ({ type: "user", message: { content: [{ type: "tool_result", tool_use_id: id, content, is_error }] } });
const reviewName = "mcp__project_resources__finish_project_review";
type StopHookOutput = { decision?: string; reason?: string; systemMessage?: string };

async function hookFixture(events: any[]) {
  const root = await mkdtemp(path.join(os.tmpdir(), "uncamp-hook-"));
  await mkdir(path.join(root, ".uncamp"));
  await writeFile(path.join(root, ".uncamp/preferences.json"), '{"configured":true}\n');
  const transcript = path.join(root, "transcript.jsonl");
  await writeFile(transcript, events.map((event) => JSON.stringify(event)).join("\n") + "\n");
  return { root, transcript };
}

test("stop review is scoped to current-turn task activity and requires a successful close", () => {
  const priorClosed = [user("Earlier task"), tool(reviewName, "old"), result("old", '{"status":"closed"}')];
  assert.equal(needsCurrentTurnReview([...priorClosed, user("New task"), tool("Bash", "work")]), true);
  assert.equal(needsCurrentTurnReview([...priorClosed, user("Question only")]), false);
  assert.equal(needsCurrentTurnReview([user("Task"), tool("Bash", "work")]), true);
  assert.equal(needsCurrentTurnReview([user("Task"), tool("Bash", "work"), tool(reviewName, "finish"), result("finish", '{"status":"closed"}')]), false);
  assert.equal(needsCurrentTurnReview([user("Task"), tool("Bash", "work"), tool(reviewName, "finish"), result("finish", "blocked", true)]), true);
  assert.equal(needsCurrentTurnReview([user("Task"), tool("Bash", "work"), tool(reviewName, "finish"), result("finish", '{"status":"closed"}'), tool("Bash", "later-work")]), true);
});

test("read-only uncamp status calls do not trigger stop continuation", () => {
  assert.equal(needsCurrentTurnReview([
    user("Show current status only"),
    tool("mcp__project_resources__review_recorded_resources", "status"),
  ]), false);
});

test("session start passes the host conversation id into uncamp context", async () => {
  const result = await runLifecycleHook("portable", "session-start", { session_id: "claude-session-123" });
  assert.match(JSON.stringify(result), /claude-session-123/);
});

// User requirement (7 Dec 2026): continuation is bounded, closure is explicit, and the hook only prompts.
test("first Claude stop emits a bounded task-specific recovery prompt", async () => {
  const { root, transcript } = await hookFixture([user("Implement the task"), tool("Bash", "work")]);
  const output = await runLifecycleHook("claude", "stop", { cwd: root, transcript_path: transcript, stop_hook_active: false }) as StopHookOutput;
  assert.deepEqual(Object.keys(output).sort(), ["decision", "reason"]);
  assert.equal(output.decision, "block");
  assert.match(output.reason!, /Read review_recorded_resources/);
  assert.match(output.reason!, /resources and persistent outputs created or changed in this task/);
  assert.match(output.reason!, /verify and record the outcome/);
  assert.match(output.reason!, /finish_project_review/);
});

test("one continuation with a nested successful finish result is not prompted again", async () => {
  const events = [
    user("Implement the task"),
    tool("Bash", "work"),
    tool(reviewName, "finish"),
    result("finish", [{ type: "text", text: JSON.stringify({ session_id: "task", status: "closed", next_session_id: "next" }) }]),
  ];
  const { root, transcript } = await hookFixture(events);
  const output = await runLifecycleHook("claude", "stop", { cwd: root, transcript_path: transcript, stop_hook_active: true }) as StopHookOutput;
  assert.deepEqual(output, {});
});

test("a failed or unavailable close remains pending after the single continuation", async () => {
  const scenarios = [
    [user("Implement the task"), tool("Bash", "work"), tool(reviewName, "finish"), result("finish", [{ type: "text", text: "Session not closed: completion evidence missing" }], true)],
    [user("Implement the task"), tool("Bash", "work")], // MCP unavailable or not reached.
  ];
  for (const events of scenarios) {
    const { root, transcript } = await hookFixture(events);
    const output = await runLifecycleHook("claude", "stop", { cwd: root, transcript_path: transcript, stop_hook_active: true }) as StopHookOutput;
    assert.match(output.systemMessage!, /review is pending/i);
    assert.match(output.systemMessage!, /status 'closed'/);
    assert.match(output.systemMessage!, /do not make another closure call/);
    assert.match(output.systemMessage!, /what remains pending and why/);
  }
});

test("stop hook only prompts and does not authorize or perform a resource action", async () => {
  const { root, transcript } = await hookFixture([user("Inspect the current task"), tool("mcp__project_resources__record_resource_action", "action")]);
  const marker = path.join(root, "resource-stays-untouched.txt");
  await writeFile(marker, "unchanged");
  const output = await runLifecycleHook("claude", "stop", { cwd: root, transcript_path: transcript, stop_hook_active: false }) as StopHookOutput;
  assert.match(output.reason!, /not authorization to clean up/);
  assert.match(output.reason!, /exact path/);
  assert.match(output.reason!, /exact identity/);
  assert.match(output.reason!, /consumers\/dependencies/);
  assert.match(output.reason!, /Leave shared or uncertain resources untouched/);
  assert.equal(await readFile(marker, "utf8"), "unchanged");
  assert.deepEqual(Object.keys(output).sort(), ["decision", "reason"]);
});
