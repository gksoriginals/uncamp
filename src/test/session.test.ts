import test from "node:test";
import assert from "node:assert/strict";
import { rename, mkdtemp, readFile, writeFile, mkdir, symlink, utimes } from "node:fs/promises";
import os from "node:os";
import path from "node:path";
import {
  noteResource,
  recordDecision,
  recordPendingQuestion,
  reportCompletion,
  getSession,
  activeSession,
  previousSessions,
  historicalResource,
  linkHistoricalReassessment,
  finishSession,
  lastReviewedAt,
  readTaskActivity,
  recordPriorActivitySeen,
  sessionId,
  unclosedTaskActivity,
  recordMemoryAccess,
  missingGuidance,
} from "../session.js";
import { writeMemory, listMemory, readMemory } from "../memory.js";
import { fingerprint } from "../trash.js";

const temp = () => mkdtemp(path.join(os.tmpdir(), "uncamp-session-"));

test("noting a resource stores its exact identity and never guesses or writes a permanent preference", async () => {
  const root = await temp();
  await writeMemory(
    root,
    "service.md",
    "# Service\n## After task\nKeep running. User said: leave it running between sessions.\n",
  );
  const first = await noteResource(root, "s", { name: "Service", location: "process:4242|service.py|/project/server.py" });
  assert.equal("memory" in first, false);
  assert.equal((await listMemory(root)).notes[0]?.name, "service.md");
  assert.equal(first.resource.decision, undefined);
  assert.equal((await noteResource(root, "s", { name: "Service", location: "process:4242|service.py|/project/server.py" })).resource.id, first.resource.id);
  await assert.rejects(finishSession(root, "s"), /decision missing/);
  await assert.rejects(
    recordDecision(root, "s", first.resource.id, { action: "keep", basis: "useful" }),
    /explicit words/,
  );
  await assert.rejects(
    recordDecision(
      root,
      "s",
      first.resource.id,
      { action: "keep", basis: "memory", user_confirmation: "not in note" },
      "service.md",
    ),
    /not in this memory/,
  );
  // Requirement (5 Dec 2026): a cited note must have been read (or written) in this task.
  await assert.rejects(
    recordDecision(root, "s", first.resource.id,
      { action: "keep", basis: "Read memory", user_confirmation: "leave it running between sessions" }, "service.md"),
    /read service\.md in this task/,
  );
  await recordMemoryAccess(root, "s", "service.md", (await readMemory(root, "service.md")).hash);
  await recordDecision(
    root,
    "s",
    first.resource.id,
    {
      action: "keep",
      basis: "Read project memory and verified identity",
      user_confirmation: "leave it running between sessions",
    },
    "service.md",
  );
  await reportCompletion(root, "s", first.resource.id, "handled", "Process identity was still present and unchanged", "Compared process ID, start time and command");
  assert.equal((await finishSession(root, "s")).status, "closed");
  assert.equal((await listMemory(root)).notes.length, 1);
});
test("generic resources support native evidence and unresolved resources block closure", async () => {
  const root = await temp(),
    row = (await noteResource(root, "s", { name: "Project resource", location: "native://project/exact-id" })).resource;
  await recordDecision(root, "s", row.id, { action: "handle", basis: "Use documented project lifecycle" });
  await assert.rejects(finishSession(root, "s"), /completion evidence/);
  await reportCompletion(root, "s", row.id, "unresolved", "Another session is using this; left untouched");
  await assert.rejects(finishSession(root, "s"), /unresolved/);
  await reportCompletion(
    root,
    "s",
    row.id,
    "handled",
    "Native command verified exact resource idle after consumer exited",
  );
  assert.equal((await finishSession(root, "s")).status, "closed");
});
test("concurrent notes and decisions preserve resources", async () => {
  const root = await temp();
  const rows = await Promise.all(
    Array.from({ length: 8 }, (_, i) => noteResource(root, "s", { name: `Resource ${i}`, location: `native://${i}` })),
  );
  await Promise.all(
    rows.map(({ resource: r }) => recordDecision(root, "s", r.id, { action: "handle", basis: "native lifecycle" })),
  );
  assert.equal((await getSession(root, "s")).resources.filter((r) => r.decision).length, 8);
});
test("session identifiers cannot traverse or collide by sanitization", () => {
  for (const id of ["../s", "a/b", "a b", "x".repeat(121)]) assert.throws(() => sessionId(id), /session_id/);
  assert.equal(sessionId("task_1-A"), "task_1-A");
});

test("closed task history is immutable; new work uses a successor and unfinished work stays active", async () => {
  const root = await temp();
  const old = (await noteResource(root, "reused", { name: "Old task", location: "native://old" })).resource;
  await recordDecision(root, "reused", old.id, { action: "keep", basis: "User instruction", user_confirmation: "leave it running" });
  await reportCompletion(root, "reused", old.id, "handled", "verified active");
  const closed = await finishSession(root, "reused");
  const file = path.join(root, ".uncamp/sessions/reused.json");
  const before = await readFile(file, "utf8");
  const next = await noteResource(root, "reused", { name: "Next task", location: "native://next" });
  assert.notEqual(next.session_id, "reused");
  assert.equal(next.session_id, closed.next_session_id);
  assert.equal(await activeSession(root, "reused"), next.session_id);
  assert.deepEqual((await getSession(root, "reused")).resources.map(r => r.id), [old.id]);
  assert.equal(next.resource.decision, undefined);
  await noteResource(root, "reused", { name: "Another resource", location: "native://another" });
  assert.equal((await getSession(root, next.session_id)).resources.length, 2);
  await assert.rejects(recordDecision(root, "reused", old.id, { action: "handle", basis: "stale task" }), /closed/);
  assert.equal(await readFile(file, "utf8"), before);
  assert.equal((await finishSession(root, "reused")).next_session_id, closed.next_session_id);
  const history = await previousSessions(root, next.session_id);
  assert.equal(history.sessions[0].resources[0].decision!.user_confirmation, "leave it running");
});

test("legacy closed tasks resolve a stable successor without rewriting history; idle finish writes nothing", async () => {
  const root = await temp();
  const dir = path.join(root, ".uncamp/sessions");
  await mkdir(dir, { recursive: true });
  const file = path.join(dir, "legacy.json");
  const text = JSON.stringify({ resources: [], ended_at: "2026-12-05T00:00:00Z" });
  await writeFile(file, text);
  const next = await activeSession(root, "legacy");
  assert.notEqual(next, "legacy");
  assert.equal(await activeSession(root, "legacy"), next);
  assert.equal(await readFile(file, "utf8"), text);
  assert.equal((await finishSession(root, next)).status, "idle");
  await assert.rejects(readFile(path.join(dir, next + ".json")), /ENOENT/);
  await writeFile(path.join(dir, "cycle.json"), JSON.stringify({resources:[], ended_at:"closed", next_session_id:"cycle"}));
  await assert.rejects(activeSession(root, "cycle"), /cyclic/);
  await writeFile(path.join(dir, "invalid.json"), JSON.stringify({resources:[], ended_at:"closed", next_session_id:"../outside"}));
  await assert.rejects(activeSession(root, "invalid"), /session_id/);
});

test("concurrent new resources from a closed seed join one successor without losing history", async () => {
  const root = await temp();
  const old = (await noteResource(root, "chat", {name:"Earlier", location:"native://earlier"})).resource;
  await recordDecision(root, "chat", old.id, {action:"handle", basis:"Documented lifecycle"});
  await reportCompletion(root, "chat", old.id, "handled", "Native result verified");
  const closed = await finishSession(root, "chat");
  const before = await readFile(path.join(root, ".uncamp/sessions/chat.json"), "utf8");
  const rows = await Promise.all(["one", "two"].map(name => noteResource(root, "chat", {name, location:`native://${name}`})));
  assert.equal(rows[0].session_id, closed.next_session_id);
  assert.equal(rows[1].session_id, closed.next_session_id);
  assert.equal((await getSession(root, rows[0].session_id)).resources.length, 2);
  assert.equal(await readFile(path.join(root, ".uncamp/sessions/chat.json"), "utf8"), before);
});


test("pending resources survive task work; reconciliation can add misses and revise decisions from task context", async () => {
  const root = await temp();
  const first = (await noteResource(root, "task", { name: "Initially noted", location: "native://first" })).resource;
  assert.equal((await getSession(root, "task")).resources[0].decision, undefined);
  await recordDecision(root, "task", first.id, { action: "keep", basis: "Initial user instruction", user_confirmation: "leave it running after this task" });
  await reportCompletion(root, "task", first.id, "handled", "Native status confirmed active");
  const missed = (await noteResource(root, "task", { name: "Recovered from task history", location: "native://missed" })).resource;
  await assert.rejects(finishSession(root, "task"), /decision missing/);
  await recordDecision(root, "task", first.id, { action: "handle", basis: "User changed instruction during task; new consumer finished; native teardown now applies" });
  assert.equal((await getSession(root, "task")).resources[0].result, undefined);
  await assert.rejects(finishSession(root, "task"), /completion evidence/);
  for (const row of [first, missed]) {
    if (row.id === missed.id) await recordDecision(root, "task", row.id, { action: "handle", basis: "Task history established exact ownership and documented lifecycle" });
    await reportCompletion(root, "task", row.id, "handled", "Native teardown verified idle");
  }
  assert.equal((await finishSession(root, "task")).status, "closed");
  assert.deepEqual((await listMemory(root)).notes, []);
});

test("uncertain lifecycle can be reported without inventing a decision; handled still needs one", async () => {
  const root = await temp();
  const row = (await noteResource(root, "task", { name: "Uncertain consumer", location: "native://uncertain" })).resource;
  await reportCompletion(root, "task", row.id, "unresolved", "Task context revealed another consumer; no lifecycle action established, left untouched");
  assert.equal((await getSession(root, "task")).resources[0].decision, undefined);
  await assert.rejects(finishSession(root, "task"), /unresolved/);
  await assert.rejects(reportCompletion(root, "task", row.id, "handled", "pretend done"), /decision first/);
});


test("previous project sessions are read-only discovery hints, including closed keeps and unresolved resources", async () => {
  const root = await temp();
  const old = (await noteResource(root, "older", { name: "Manually started project resource", location: "native://project/old" })).resource;
  await recordDecision(root, "older", old.id, { action: "keep", basis: "Explicit instruction", user_confirmation: "leave this resource up between tasks" });
  await reportCompletion(root, "older", old.id, "handled", "Native status verified active");
  await finishSession(root, "older");
  const pending = (await noteResource(root, "interrupted", { name: "Another agent's leftover", location: "native://project/pending" })).resource;
  await reportCompletion(root, "interrupted", pending.id, "unresolved", "Consumer status unknown");
  const current = (await noteResource(root, "now", { name: "Current task", location: "native://project/current" })).resource;
  const file = path.join(root, ".uncamp/sessions/older.json"), before = await readFile(file, "utf8");
  const history = await previousSessions(root, "now");
  assert.deepEqual(history.sessions.map(s => s.session_id), ["interrupted", "older"]);
  assert.equal(history.sessions[1].resources[0].decision?.user_confirmation, "leave this resource up between tasks");
  assert.equal(history.sessions[1].resources[0].reassessed, false);
  assert.equal(history.sessions[0].resources[0].result?.status, "unresolved");
  assert.equal((await getSession(root, "now")).resources[0].id, current.id);
  assert.equal((await getSession(root, "now")).resources.length, 1);
  assert.equal(await readFile(file, "utf8"), before);
  assert.deepEqual((await previousSessions(await temp(), "now")).sessions, []);
});

test("historical discovery reports unsupported records without migration and refuses redirected state", async () => {
  const root = await temp(), dir = path.join(root, ".uncamp/sessions");
  await mkdir(dir, { recursive: true });
  await writeFile(path.join(dir, "legacy.json"), '{"items":[]}');
  await writeFile(path.join(dir, "broken.json"), '{');
  await writeFile(path.join(dir, "invalid.json"), '{"resources":[null]}');
  await writeFile(path.join(dir, "ignored.json.lock"), 'lock');
  await writeFile(path.join(dir, "null.json"), 'null');
  assert.deepEqual((await previousSessions(root, "now")).unsupported_files, ["broken.json", "invalid.json", "legacy.json", "null.json"]);
  assert.equal(await readFile(path.join(dir, "legacy.json"), "utf8"), '{"items":[]}');
  const outside = path.join(await temp(), "outside.json");
  await writeFile(outside, '{"resources":[]}');
  await symlink(outside, path.join(dir, "redirected.json"));
  await assert.rejects(previousSessions(root, "now", undefined, 1), /symlinked state/);
});

test("closed or interrupted prior candidates can be linked to a fresh reassessment without changing their receipt", async () => {
  const root = await temp();
  const old = (await noteResource(root, "old", { name: "Chunk worktree", location: "/worktrees/chunk-01" })).resource;
  await recordDecision(root, "old", old.id, { action: "leave untouched", basis: "Earlier task ended before checking current consumers", disposition: "leave", no_guidance_reason: "Temporary review gap" });
  await reportCompletion(root, "old", old.id, "handled", "No lifecycle action; current consumers were not established");
  const oldReceipt = await readFile(path.join(root, ".uncamp/sessions/old.json"), "utf8");

  const current = (await noteResource(root, "current", { name: "Chunk worktree", location: "/worktrees/chunk-01" })).resource;
  await linkHistoricalReassessment(root, "current", current.id, "old", old.id);
  await recordDecision(root, "current", current.id, { action: "retain during active follow-up", basis: "Verified the worktree is still the source of an open follow-up", disposition: "leave", no_guidance_reason: "Fresh check recorded" });
  await reportCompletion(root, "current", current.id, "handled", "Branch still has pending work");
  await finishSession(root, "current");
  const history = await previousSessions(root, "future");
  assert.equal(history.sessions.find(s => s.session_id === "old")?.resources[0]?.reassessed, true);
  assert.equal(await readFile(path.join(root, ".uncamp/sessions/old.json"), "utf8"), oldReceipt, "historical receipt is unchanged");
});

test("history pages bound resource exposure, preserve all keeps and fetch exact full evidence read-only", async () => {
  const root = await temp();
  for (let i = 0; i < 5; i++) {
    const row = (await noteResource(root, "old", { name: `Resource ${i}`, location: `native://${i}` })).resource;
    await recordDecision(root, "old", row.id, { action: "keep", basis: "Long research ".repeat(100), user_confirmation: `leave resource ${i} running` });
    await reportCompletion(root, "old", row.id, "handled", "Long historical evidence ".repeat(100));
  }
  const before = await readFile(path.join(root, ".uncamp/sessions/old.json"), "utf8");
  let page = await previousSessions(root, "now", undefined, 2);
  const seen: string[] = [];
  for (;;) {
    const rows = page.sessions.flatMap(s => s.resources);
    assert.ok(rows.length <= 2);
    for (const row of rows) {
      seen.push(row.id);
      assert.match(row.decision!.user_confirmation!, /^leave resource/);
      assert.equal("basis" in row.decision!, false);
      assert.equal("evidence" in row.result!, false);
      const detail = await historicalResource(root, "now", "old", row.id);
      assert.match(detail.resource.result!.evidence, /Long historical evidence/);
    }
    if (!page.has_more) break;
    assert.ok(page.next_cursor);
    page = await previousSessions(root, "now", page.next_cursor, 2);
  }
  assert.equal(new Set(seen).size, 5);
  assert.equal(await readFile(path.join(root, ".uncamp/sessions/old.json"), "utf8"), before);
  const first = await previousSessions(root, "now", undefined, 1);
  await noteResource(root, "new-history", { name: "Changed history", location: "native://new" });
  await assert.rejects(previousSessions(root, "now", first.next_cursor, 1), /history changed/);
  await assert.rejects(previousSessions(root, "now", "invalid"), /invalid cursor/);
  await assert.rejects(previousSessions(root, "now", undefined, 0), /history_limit/);
  await assert.rejects(historicalResource(root, "now", "../outside", "id"), /session_id/);
  await assert.rejects(historicalResource(root, "now", "old", "unknown"), /not found/);
});

test("empty reviews persist partial coverage in history, advance tasks and remain immutable", async () => {
  const root = await temp();
  const review = { summary: "Checked task commands and project build configuration", candidates_reconciled: true as const,
    gaps: ["Builder unavailable; cache attribution not checked"] };
  const closed = await finishSession(root, "empty-review", review);
  assert.equal(closed.status, "closed");
  assert.equal(closed.discovery, "partial");
  assert.deepEqual((await getSession(root, "empty-review")).review, review);
  assert.equal(await activeSession(root, "empty-review"), closed.next_session_id);
  assert.deepEqual((await previousSessions(root, closed.next_session_id!)).sessions[0].review, review);
  const retried = await finishSession(root, "empty-review", {summary: "Different retry", candidates_reconciled: true, gaps: []});
  assert.deepEqual(retried, closed);
});

test("review does not override unresolved candidates or claim exhaustive discovery", async () => {
  const root = await temp();
  const review = {summary: "Checked project task outputs and current consumers", candidates_reconciled: true as const, gaps: []};
  const row = (await noteResource(root, "review", {name: "Candidate", location: "native://exact"})).resource;
  await reportCompletion(root, "review", row.id, "unresolved", "Current consumer unknown");
  await assert.rejects(finishSession(root, "review", review), /unresolved/);
  assert.equal((await getSession(root, "review")).review, undefined);
  await recordDecision(root, "review", row.id, {action: "handle", basis: "Current lifecycle established", no_guidance_reason: "Fixture one-off"});
  await reportCompletion(root, "review", row.id, "handled", "Native action verified");
  assert.equal((await finishSession(root, "review", review)).discovery, "agent_reported");
  assert.equal((await finishSession(root, "internal")).discovery, "not_reported");
  await assert.rejects(finishSession(root, "bad", {...review, summary: " "}), /review needs/);
});

test("pending user questions route to the parent, allow other handled work to close, and never transfer approval", async () => {
  const root = await temp();
  const review = { summary: "Checked project resources and task outputs", candidates_reconciled: true as const, gaps: [] };
  const handled = (await noteResource(root, "parent-task", { name: "Build output", location: "native://build-output" })).resource;
  await recordDecision(root, "parent-task", handled.id, { action: "retain for active release", disposition: "leave", basis: "Release still consumes it", no_guidance_reason: "One-off release" });
  await reportCompletion(root, "parent-task", handled.id, "handled", "Release job still references the output");
  await assert.rejects(recordPendingQuestion(root, "parent-task", handled.id, "Change this?", "Stop", "Needs user direction"), /undecided or unresolved/);
  const waiting = (await noteResource(root, "parent-task", { name: "Old backup set", location: "native://backup-set" })).resource;
  await recordPendingQuestion(root, "parent-task", waiting.id, "Can these backups be removed?", "Keep until migration completes", "They may be the only rollback copy; migration state needs user confirmation.");
  const saved = await getSession(root, "parent-task");
  assert.equal(saved.resources[1].decision, undefined);
  assert.equal(saved.resources[1].result, undefined);
  assert.equal((await finishSession(root, "parent-task", review)).status, "closed");
  const next = (await finishSession(root, "parent-task", review)).next_session_id!;
  const history = await previousSessions(root, next);
  const oldQuestion = history.sessions[0].resources.find((r) => r.id === waiting.id)?.pending_question;
  assert.equal(oldQuestion?.recommendation, "Keep until migration completes");
  assert.equal(history.totals.waiting_on_user, 1);
  const fresh = (await noteResource(root, next, { name: "Old backup set", location: "native://backup-set" })).resource;
  await recordDecision(root, next, fresh.id, { action: "archive after migration", disposition: "act", basis: "Fresh verification found migration complete", no_guidance_reason: "Current review" });
  assert.equal((await getSession(root, next)).resources[0].pending_question, undefined);
  await linkHistoricalReassessment(root, next, fresh.id, "parent-task", waiting.id);
  assert.equal((await previousSessions(root, next)).pending_questions.length, 0);
});


// Requirement (5 Dec 2026): task state holds this resource's decision and outcome; resource memory holds
// reusable handling guidance for any outcome. Closure links each decided resource to a note or a reason.
test("closure requires each decided resource to link guidance; linking after acting keeps the verified result", async () => {
  const root = await temp();
  const review = { summary: "Checked task outputs and project configuration", candidates_reconciled: true as const, gaps: [] };
  const row = (await noteResource(root, "learn", { name: "Build cache", location: "native://cache" })).resource;
  await recordDecision(root, "learn", row.id, { action: "handle", basis: "Prune entries unused for a week" });
  await reportCompletion(root, "learn", row.id, "handled", "Prune verified");
  assert.deepEqual(missingGuidance(await getSession(root, "learn")), ["Build cache"]);
  await assert.rejects(finishSession(root, "learn", review), /memory link missing.*Build cache/s);
  await assert.rejects(recordDecision(root, "learn", row.id, { action: "handle", basis: "Prune entries unused for a week" }, "cache.md"), /does not exist/);
  const written = await writeMemory(root, "cache.md", "# Build cache\n\n## Pruning\nCheck image holders first; verify with the native disk report.\n");
  await recordMemoryAccess(root, "learn", "cache.md", written.hash, true);
  await assert.rejects(recordDecision(root, "learn", row.id,
    { action: "handle", basis: "x", memory_name: "cache.md", no_guidance_reason: "y" }), /not both/);
  const linked = await recordDecision(root, "learn", row.id, { action: "handle", basis: "Prune entries unused for a week" }, "cache.md");
  assert.equal(linked.result?.status, "handled", "linking guidance must not discard the verified result");
  assert.equal(linked.decision?.memory_hash, written.hash);
  const closed = await finishSession(root, "learn", review);
  assert.equal(closed.resources[0].memory_name, "cache.md");
  const changed = await recordDecision(root, "next", (await noteResource(root, "next", { name: "Other", location: "native://other" })).resource.id,
    { action: "stop", basis: "Done", no_guidance_reason: "One-off fixture" });
  assert.equal(changed.decision?.no_guidance_reason, "One-off fixture");
});

test("related resource identities are validated and remain visible in historical discovery", async () => {
  const root = await temp();
  const job = (await noteResource(root, "watch-task", { name: "Release job", location: "github-run:42" })).resource;
  const watcher = (await noteResource(root, "watch-task", {
    name: "Release watcher", location: "process:1234", related_resource_ids: [job.id, job.id],
  })).resource;
  assert.deepEqual(watcher.related_resource_ids, [job.id]);
  await assert.rejects(
    noteResource(root, "watch-task", { name: "Unknown link", location: "process:1235", related_resource_ids: ["missing"] }),
    /already noted in this task/,
  );
  await assert.rejects(
    noteResource(root, "watch-task", { name: "Self link", location: watcher.location, related_resource_ids: [watcher.id] }),
    /cannot be related to itself/,
  );
  const history = await previousSessions(root, "next-task");
  assert.deepEqual(history.sessions.find((session) => session.session_id === "watch-task")?.resources[1]?.related_resource_ids, [job.id]);
});

test("guidance applies to every outcome, a later session reuses a note only after reading it, and stale reads do not count", async () => {
  const root = await temp();
  const review = { summary: "Checked fixture", candidates_reconciled: true as const, gaps: [] };
  const a = (await noteResource(root, "a", { name: "Preview server", location: "native://preview" })).resource;
  await recordDecision(root, "a", a.id, { action: "stop", basis: "Started for a check; no consumer remains" });
  await reportCompletion(root, "a", a.id, "handled", "Stopped and verified");
  const note = await writeMemory(root, "preview-server.md", "# Preview server\n\n## After a task check\nStop it when no consumer remains; verify the port is free.\n");
  await recordMemoryAccess(root, "a", "preview-server.md", note.hash, true);
  await recordDecision(root, "a", a.id, { action: "stop", basis: "Started for a check; no consumer remains" }, "preview-server.md");
  await finishSession(root, "a", review);
  const b = (await noteResource(root, "b", { name: "Preview server", location: "native://preview-2" })).resource;
  await assert.rejects(recordDecision(root, "b", b.id, { action: "stop", basis: "Followed note" }, "preview-server.md"), /read preview-server\.md in this task/);
  await recordMemoryAccess(root, "b", "preview-server.md", note.hash);
  const updated = await writeMemory(root, "preview-server.md", "# Preview server\n\n## After a task check\nStop it when no consumer remains; verify the port is free.\n\n## Shared demo\nLeave it.\n", note.hash);
  await assert.rejects(recordDecision(root, "b", b.id, { action: "stop", basis: "Followed note" }, "preview-server.md"), /read preview-server\.md in this task/);
  await recordMemoryAccess(root, "b", "preview-server.md", updated.hash);
  const reused = await recordDecision(root, "b", b.id, { action: "stop", basis: "Note conditions verified: no consumer" }, "preview-server.md");
  assert.equal(reused.decision?.memory_hash, updated.hash);
});

test("irreversible native actions need the user's approval; memory-only access is not task history", async () => {
  const root = await temp();
  const row = (await noteResource(root, "irr", { name: "Volumes", location: "native://volumes" })).resource;
  await assert.rejects(recordDecision(root, "irr", row.id, { action: "handle", basis: "Delete", irreversible: true }), /irreversible/);
  await assert.rejects(recordDecision(root, "irr", row.id, {
    action: "Delete the exact resource", basis: "Delete", irreversible: true,
    user_approval: "Approved",
  }), /exact identity/);
  await assert.rejects(recordDecision(root, "irr", row.id, {
    action: "Delete the exact resource", basis: "Delete", irreversible: true,
    user_approval: "Approved", approved_identity: "native://other",
  }), /exact identity/);
  const ok = await recordDecision(root, "irr", row.id, {
    action: "Delete the exact resource", basis: "Delete", irreversible: true,
    user_approval: "Approved", approved_identity: row.location,
  });
  assert.equal(ok.decision?.user_approval, "Approved");
  assert.equal(ok.decision?.approved_identity, row.location);
  const note = await writeMemory(root, "x.md", "# X\n\n## S\nR.\n");
  await recordMemoryAccess(root, "reader", "x.md", note.hash);
  assert.equal((await previousSessions(root, "now")).sessions.some((s) => s.session_id === "reader"), false);
  assert.equal((await finishSession(root, "reader")).status, "idle");
  await assert.rejects(recordMemoryAccess(root, "reader", "../bad.md", note.hash), /resource filename/);
});

test("native action vocabulary is open and records how the agent verified the result", async () => {
  const root = await temp();
  const row = (await noteResource(root, "native-actions", { name: "Project setup", location: "file:///workspace/project/config/tool.json" })).resource;
  await recordDecision(root, "native-actions", row.id, {
    action: "Restore the project configuration from the recorded baseline",
    disposition: "act",
    basis: "The current diff is the unused setup change created by the completed task",
  });
  await reportCompletion(root, "native-actions", row.id, "handled", "Diff matches the committed baseline", "Compared current file with git show HEAD:path");
  const saved = (await getSession(root, "native-actions")).resources[0]!;
  assert.equal(saved.decision?.action, "Restore the project configuration from the recorded baseline");
  assert.equal(saved.result?.verification_method, "Compared current file with git show HEAD:path");
  assert.equal((await finishSession(root, "native-actions")).status, "closed");
});

test("disk retirement records exact path approval and a current fingerprint before native action", async () => {
  const root = await temp(), file = path.join(await temp(), "build-output");
  await writeFile(file, "reproducible artifact");
  const row = (await noteResource(root, "disk-retirement", { name: "Build output", location: file })).resource;
  const expectedFingerprint = await fingerprint(file);
  const args = {
    action: "Move the approved build output to the platform Trash",
    disposition: "act" as const,
    basis: "Reproducible output with no consumers",
    disk_retirement: true,
    expected_fingerprint: expectedFingerprint,
    approved_path: file,
    user_approval: "Approved exact-path Trash",
  };
  await assert.rejects(recordDecision(root, "disk-retirement", row.id, { ...args, user_approval: "" }), /approval marker/);
  await assert.rejects(recordDecision(root, "disk-retirement", row.id, { ...args, approved_path: file + "-other" }), /does not match/);
  await writeFile(file, "changed after inspection");
  await assert.rejects(recordDecision(root, "disk-retirement", row.id, args), /fingerprint changed/);
  const fresh = { ...args, expected_fingerprint: await fingerprint(file) };
  const recorded = await recordDecision(root, "disk-retirement", row.id, fresh);
  assert.equal(recorded.decision?.approved_path, file);
  assert.equal(recorded.decision?.disk_retirement, true);
  assert.equal(recorded.decision?.user_approval, "Approved exact-path Trash");

  const session = "disk-retirement";
  const destination = path.join(await temp(), "build-output");
  const method = "Checked original and destination";
  await writeFile(destination, "unrelated existing file");
  await assert.rejects(reportCompletion(root, session, row.id, "handled", "Moved", method), /requires retired_to/);
  await assert.rejects(reportCompletion(root, session, row.id, "handled", "Moved", method, destination), /still in place/);
  assert.equal((await getSession(root, session)).resources[0]?.result, undefined);
  const unresolved = await reportCompletion(root, session, row.id, "unresolved", "Move blocked");
  assert.equal(unresolved.result?.status, "unresolved");
  assert.equal(unresolved.result?.retired_to, undefined);

  const moved = path.join(await temp(), "build-output");
  await rename(file, moved);
  await reportCompletion(root, session, row.id, "handled", "Original gone and destination exists", method, moved);
  assert.equal((await getSession(root, session)).resources[0]?.result?.retired_to, moved);
  await finishSession(root, session);
  const history = await previousSessions(root, "other-task");
  assert.equal(history.sessions.find(item => item.session_id === session)?.resources[0]?.result?.retired_to, moved);
});

test("lastReviewedAt tracks latest closed review only and ignores unclosed or malformed sessions", async () => {
  const root = await temp();
  assert.equal(await lastReviewedAt(root), null);
  await noteResource(root, "open-task", { name: "Open", location: "native://open" });
  assert.equal(await lastReviewedAt(root), null);
  await mkdir(path.join(root, ".uncamp", "sessions"), { recursive: true });
  await writeFile(path.join(root, ".uncamp", "sessions", "broken.json"), "{not-json");
  await finishSession(root, "internal-only");
  assert.equal(await lastReviewedAt(root), null);
  const review = { summary: "Checked project resources", candidates_reconciled: true as const, gaps: [] };
  await finishSession(root, "first-review", review);
  const firstAt = await lastReviewedAt(root);
  assert.ok(firstAt);
  await new Promise((r) => setTimeout(r, 15));
  await finishSession(root, "second-review", review);
  const secondAt = await lastReviewedAt(root);
  assert.ok(secondAt && Date.parse(secondAt) >= Date.parse(firstAt));
});

test("readTaskActivity deduplicates, sanitizes, reports truncation, and unclosedTaskActivity surfaces interrupted breadcrumbs", async () => {
  const root = await temp();
  const sessionsDir = path.join(root, ".uncamp", "sessions");
  await mkdir(sessionsDir, { recursive: true });
  const activityFile = path.join(sessionsDir, "act-task.activity.jsonl");
  const extraLines = Array.from({ length: 32 }, (_, i) =>
    JSON.stringify({ at: `2026-12-07T10:00:${String(i).padStart(2, "0")}Z`, tool: "Bash", background: false, command_head: `cmd-${i}` }),
  );
  await writeFile(activityFile, [
    JSON.stringify({ at: "2026-12-07T09:59:00Z", tool: "Bash", background: true, command: "TOKEN=sk-secret123456 npm run dev --password p", job_id: "b1" }),
    JSON.stringify({ at: "2026-12-07T09:59:05Z", tool: "Bash", background: true, command: "TOKEN=sk-secret123456 npm run dev --password p", job_id: "b2", exit_code: 0 }),
    ...extraLines,
    "{malformed-line",
  ].join("\n") + "\n");
  const summary = await readTaskActivity(root, "act-task");
  assert.ok(summary);
  assert.equal(summary.total_events, 34);
  assert.equal(summary.truncated, true);
  assert.equal(summary.omitted_items, 3);
  assert.equal(summary.items.length, 30);

  // Unclosed prior activity is bounded to 5 most recent files; closing a review acknowledges only those 5 so omitted sessions remain visible next time.
  const twoHoursAgo = new Date(Date.now() - 2 * 60 * 60 * 1000);
  await utimes(activityFile, twoHoursAgo, twoHoursAgo);
  for (let i = 0; i < 6; i++) {
    const f = path.join(sessionsDir, `orphan-${i}.activity.jsonl`);
    await writeFile(f, JSON.stringify({ at: `2026-12-07T08:0${i}:00Z`, tool: "Bash", background: true, command_head: "npm" }) + "\n");
    const t = new Date(Date.now() - (i === 0 ? 3 * 60 * 60 * 1000 : (10 - i) * 1000));
    await utimes(f, t, t);
  }
  const prior = await unclosedTaskActivity(root, "next-task");
  assert.equal(prior.sessions.length, 5);
  assert.equal(prior.truncated, true);
  assert.equal(prior.omitted_sessions, 2);
  await recordPriorActivitySeen(root, "next-task", prior.seen);
  await finishSession(root, "next-task", { summary: "Checked task", candidates_reconciled: true, gaps: [] });
  // Closing another session must never delete an unclosed session's activity.
  assert.ok(await readTaskActivity(root, "act-task"), "closing another session must never delete an unclosed session's activity");
  // Next review skips the 5 acknowledged sessions, while the 2 previously omitted sessions remain eligible.
  const history = await previousSessions(root, "third-task");
  const after = await unclosedTaskActivity(root, "third-task", history.acknowledged_activity);
  assert.equal(after.sessions.length, 2);
  assert.equal(after.truncated, undefined);
  assert.deepEqual(after.sessions.map((s) => s.session_id).sort(), ["act-task", "orphan-0"]);
  // Closing act-task itself removes its own scratch file.
  await finishSession(root, "act-task", { summary: "Checked act-task", candidates_reconciled: true, gaps: [] });
  assert.equal(await readTaskActivity(root, "act-task"), undefined);
});
