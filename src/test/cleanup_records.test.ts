import test from "node:test";
import assert from "node:assert/strict";
import { mkdtemp } from "node:fs/promises";
import os from "node:os";
import path from "node:path";
import { dumpFrontmatter, loadFrontmatter, validateMemoryEvent, SchemaError } from "../core.js";
import { writeEventsMarkdown, readEvents } from "../memory.js";

const event = () => ({
  schema_version: 1,
  event_id: "cleanup-1",
  event_type: "cleanup_outcome",
  what: { id: "a", kind: "build", location: "/fixture/out", bytes: 100, completeness: "known" },
  why: "Moved approved output to Trash",
  claim: "observed",
  agent: { harness: "codex", session_id: "s" },
  project: { id: "p", consumers: [] },
  created: { at: "2026-11-14T12:00:00Z", source: "observed" },
  can_go_when: "Retain receipt",
  evidence_ids: ["receipt-1"],
  correction_of: null,
  cleanup: { outcome: "moved", operation_id: "op-1", trash_destination: "/fixture/trash/out" },
});

test("structured cleanup outcome survives Markdown round trip", async () => {
  const root = await mkdtemp(path.join(os.tmpdir(), "uncamp-cleanup-"));
  const memory = path.join(root, "memory");
  const e = event();
  validateMemoryEvent(e);
  const roundTrip = loadFrontmatter(dumpFrontmatter({ cleanup: e.cleanup }, "body"));
  assert.deepEqual(roundTrip[0].cleanup, e.cleanup);
  await writeEventsMarkdown(memory, [e]);
  assert.deepEqual((await readEvents(memory))[0]?.cleanup, e.cleanup);
  assert.equal((await readEvents(memory))[0]?.what.bytes, 100);
});

test("cleanup outcomes require complete evidence for moves and stopped workloads", () => {
  const moved = event();
  delete (moved.cleanup as any).trash_destination;
  assert.throws(() => validateMemoryEvent(moved), /cleanup.trash_destination/);
  const stopped: any = event();
  stopped.what = {
    id: "server",
    kind: "process",
    name: "Server",
    location: "runtime://process/42",
    bytes: null,
    completeness: "unknown",
    runtime_identity: { kind: "process", id: "42", started_at: "2026-11-21T12:00:00Z", executable: "/usr/bin/node" },
  };
  stopped.cleanup = {
    outcome: "stopped",
    operation_id: "stop-1",
    runtime_identity: structuredClone(stopped.what.runtime_identity),
  };
  validateMemoryEvent(stopped);
  stopped.cleanup.runtime_identity.id = "reused-pid";
  assert.throws(() => validateMemoryEvent(stopped), /must match/);
  stopped.cleanup.runtime_identity = structuredClone(stopped.what.runtime_identity);
  stopped.what.bytes = 100;
  assert.throws(() => validateMemoryEvent(stopped), /cannot claim reclaimed bytes/);
});

test("nothing-to-clean requires a completed inspection and legacy outcome records remain valid", () => {
  const e: any = event();
  e.what.bytes = 0;
  e.cleanup = { outcome: "nothing_to_clean", operation_id: "review-1" };
  assert.throws(() => validateMemoryEvent(e), SchemaError);
  e.cleanup.scope_complete = true;
  e.cleanup.reviewed_paths = ["/fixture/out"];
  assert.doesNotThrow(() => validateMemoryEvent(e));
  delete e.cleanup;
  assert.doesNotThrow(() => validateMemoryEvent(e));
});
