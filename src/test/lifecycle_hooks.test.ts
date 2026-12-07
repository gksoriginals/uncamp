import test from "node:test";
import assert from "node:assert/strict";
import { mkdtemp, mkdir, writeFile } from "node:fs/promises";
import os from "node:os";
import path from "node:path";
import { needsCurrentTurnReview, runLifecycleHook } from "../lifecycleHooks.js";

const user = (text: string) => ({ type: "user", message: { role: "user", content: [{ type: "text", text }] } });
const tool = (name: string, id: string) => ({ type: "assistant", message: { content: [{ type: "tool_use", id, name, input: {} }] } });
const result = (id: string, content: string, is_error = false) => ({ type: "user", message: { content: [{ type: "tool_result", tool_use_id: id, content, is_error }] } });
const reviewName = "mcp__project_resources__finish_project_review";

test("stop review is scoped to current-turn task activity and requires a successful close", () => {
  const priorClosed = [user("Earlier task"), tool(reviewName, "old"), result("old", '{"status":"closed"}')];
  assert.equal(needsCurrentTurnReview([...priorClosed, user("New task"), tool("Bash", "work")]), true);
  assert.equal(needsCurrentTurnReview([...priorClosed, user("Question only")]), false);
  assert.equal(needsCurrentTurnReview([user("Task"), tool("Bash", "work")]), true);
  assert.equal(needsCurrentTurnReview([user("Task"), tool("Bash", "work"), tool(reviewName, "finish"), result("finish", '{"status":"closed"}')]), false);
  assert.equal(needsCurrentTurnReview([user("Task"), tool("Bash", "work"), tool(reviewName, "finish"), result("finish", "blocked", true)]), true);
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

test("stop hook asks Claude to finish but never runs a project action", async () => {
  const root = await mkdtemp(path.join(os.tmpdir(), "uncamp-hook-"));
  await mkdir(path.join(root, ".uncamp"));
  await writeFile(path.join(root, ".uncamp/preferences.json"), '{"configured":true}\n');
  const transcript = path.join(root, "transcript.jsonl");
  const events = [user("Implement the task"), tool("Bash", "work")];
  await writeFile(transcript, events.map((event) => JSON.stringify(event)).join("\n") + "\n");
  const result = await runLifecycleHook("claude", "stop", { cwd: root, transcript_path: transcript, stop_hook_active: false });
  assert.deepEqual(result, {
    decision: "block",
    reason: "Before finishing, follow uncamp-session-end for the current task: review recorded and older project resources, reconcile candidates from this task, record one exact identity per independently addressable resource, perform only evidence-backed authorized actions, verify outcomes, and close with finish_project_review. The hook performs no project action.",
  });
});
