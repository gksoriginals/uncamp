import test from "node:test";
import assert from "node:assert/strict";
import { mkdtemp } from "node:fs/promises";
import os from "node:os";
import path from "node:path";
import { SchemaError } from "../core.js";
import { currentItems, readEvents, writeEventsMarkdown } from "../memory.js";

const recommendation = (situation: string, text: string) => ({
  situation,
  recommendation: text,
  scope: "This exact project resource.",
  conditions: ["Checks finished."],
  rechecks: ["Confirm exact path and consumers."],
  evidence: "The project runner creates this output.",
  sources: ["scripts/check.py"],
});
const event = (id = "guidance-1", correction_of: string | null = null): any => ({
  schema_version: 2,
  event_id: id,
  event_type: "item_instruction",
  what: { id: "build-output", name: "Build output", kind: "generated build output", location: "/tmp/build" },
  recommendations: [recommendation("After checks", "Review exact output")],
  claim: "verified",
  agent: { harness: "codex", session_id: "session" },
  project: { id: "fixture", consumers: [] },
  created: { at: "2026-11-28T10:00:00Z", source: "observed" },
  correction_of,
});

test("one item preserves multiple situation recommendations and revisions retain history", async () => {
  const root = await mkdtemp(path.join(os.tmpdir(), "uncamp-items-"));
  const memory = path.join(root, ".uncamp", "memory");
  const first = event();
  first.recommendations.push(recommendation("While debugging", "Keep output available"));
  await writeEventsMarkdown(memory, [first]);
  assert.deepEqual(
    (await currentItems(await readEvents(memory)))[0]?.recommendations.map((r: any) => r.situation),
    ["After checks", "While debugging"],
  );
  const revised = event("guidance-2", "guidance-1");
  revised.recommendations.push(recommendation("During a build", "Keep in use"));
  await writeEventsMarkdown(memory, [revised]);
  assert.equal((await readEvents(memory)).length, 2);
  assert.equal((await currentItems(await readEvents(memory)))[0]?.event_id, "guidance-2");
  await assert.rejects(writeEventsMarkdown(memory, [event("stale")]), /changed since/);
});

test("legacy global action fields and recommendation omissions are rejected", async () => {
  const root = await mkdtemp(path.join(os.tmpdir(), "uncamp-items-"));
  const memory = path.join(root, "memory");
  const legacy = event();
  legacy.action = "Keep";
  legacy.why = "Project context";
  await assert.rejects(writeEventsMarkdown(memory, [legacy]), /unsupported resource guidance fields/);
  const missing = event();
  delete missing.recommendations[0].sources;
  await assert.rejects(writeEventsMarkdown(memory, [missing]), SchemaError);
});

test("cleanup outcomes do not create current guidance rows", async () => {
  const root = await mkdtemp(path.join(os.tmpdir(), "uncamp-items-"));
  const memory = path.join(root, "memory");
  await writeEventsMarkdown(memory, [event()]);
  const outcome = {
    schema_version: 1,
    event_id: "outcome-1",
    event_type: "cleanup_outcome",
    what: event().what,
    action: "Kept",
    why: "Verified outcome.",
    claim: "verified",
    agent: event().agent,
    project: event().project,
    created: event().created,
    can_go_when: "Already complete.",
    evidence_ids: ["receipt"],
    correction_of: null,
    cleanup: { outcome: "kept", operation_id: "op-1" },
  };
  await writeEventsMarkdown(memory, [outcome]);
  assert.equal((await currentItems(await readEvents(memory))).length, 1);
});
