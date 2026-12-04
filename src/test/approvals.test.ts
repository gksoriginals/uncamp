import test from "node:test";
import assert from "node:assert/strict";
import { mkdtemp } from "node:fs/promises";
import os from "node:os";
import path from "node:path";
import { loadProjectApprovals } from "../approvals.js";
import { writeEventsMarkdown, readEvents } from "../memory.js";

const event = (eventId: string, correction_of: string | null = null, approvals: any[] = []) => ({
  schema_version: 2,
  event_id: eventId,
  event_type: "item_instruction",
  what: { id: "dist", kind: "builds", location: "/tmp/dist", name: "dist" },
  recommendations: [
    {
      situation: "After build",
      recommendation: "Review exact path",
      scope: "dist",
      conditions: [],
      rechecks: [],
      evidence: "Build config creates it",
      sources: ["build config"],
    },
  ],
  approvals,
  claim: "observed",
  agent: { harness: "codex", session_id: "s" },
  project: { id: "p", consumers: [] },
  created: { at: "2026-01-01T00:00:00Z", source: "observed" },
  correction_of,
});

test("approvals survive frontmatter storage and load from current project memory", async () => {
  const root = await mkdtemp(path.join(os.tmpdir(), "uncamp-approvals-"));
  const memory = path.join(root, ".uncamp", "memory");
  await writeEventsMarkdown(memory, [event("e1", null, [{ path: "/tmp/dist", fingerprint: "fp-dist" }])]);
  assert.equal((await readEvents(memory))[0]?.approvals[0]?.fingerprint, "fp-dist");
  assert.deepEqual(await loadProjectApprovals(root), [{ path: "/tmp/dist", fingerprint: "fp-dist" }]);
});

test("an approval removed by a newer revision is no longer loaded", async () => {
  const root = await mkdtemp(path.join(os.tmpdir(), "uncamp-approvals-"));
  const memory = path.join(root, ".uncamp", "memory");
  await writeEventsMarkdown(memory, [
    event("v1", null, [{ path: "/tmp/dist", fingerprint: "fp-old" }]),
    event("v2", "v1", []),
  ]);
  assert.deepEqual(await loadProjectApprovals(root), []);
});
