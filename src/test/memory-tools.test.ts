import test from "node:test";
import assert from "node:assert/strict";
import { mkdtemp, readFile, writeFile } from "node:fs/promises";
import os from "node:os";
import path from "node:path";
import { writeEventsMarkdown, readEvents } from "../memory.js";
import { listMemory, viewMemory, editMemory, deleteMemory, savedMemory } from "../guidance.js";

const fixture = (id = "memory-1", correction_of: string | null = null) => ({
  schema_version: 2,
  event_id: id,
  event_type: "item_instruction",
  what: { id: "resource:web", name: "Preview server", kind: "preview server", location: "/tmp/preview" },
  recommendations: [
    {
      situation: "After checks",
      recommendation: "stop: stop the preview",
      scope: "this project",
      conditions: ["checks finished"],
      rechecks: ["confirm pid"],
      evidence: "Started for this task",
      sources: ["user: stop it after checks"],
    },
  ],
  claim: "verified",
  agent: { harness: "codex", session_id: "s1" },
  project: { id: "p1", consumers: [] },
  created: { at: "2026-11-28T10:00:00Z", source: "observed" },
  correction_of,
});
const setup = async () => {
  const root = await mkdtemp(path.join(os.tmpdir(), "uncamp-memory-"));
  const memory = path.join(root, ".uncamp", "memory");
  await writeEventsMarkdown(memory, [fixture()]);
  return { root, memory };
};

test("memory listing and view expose the current note and complete revision history", async () => {
  const { root, memory } = await setup();
  await writeEventsMarkdown(memory, [fixture("memory-2", "memory-1")]);
  const listed = await listMemory(root);
  assert.equal(listed.count, 1);
  assert.equal(listed.entries[0]?.id, "resource:web");
  const viewed = await viewMemory(root, "resource:web");
  assert.equal(viewed.event_id, "memory-2");
  assert.deepEqual(viewed.history, ["memory-1", "memory-2"]);
  assert.match(viewed.markdown, /event_id: memory-2/);
});

test("memory edits require user words and reject stale base revisions", async () => {
  const { root } = await setup();
  const a = {
    item_id: "resource:web",
    base_event_id: "memory-1",
    recommendations: fixture().recommendations,
    reason: "correct it",
    sources: ["inspection: checked"],
  };
  await assert.rejects(editMemory(root, a), /user:/);
  const revised = await editMemory(root, { ...a, sources: ["user: correct this"] });
  assert.equal(revised.status, "edited");
  await assert.rejects(editMemory(root, { ...a, sources: ["user: correct this"] }), /changed since it was read/);
});

test("memory deletion trashes every revision and removes resource identity", async () => {
  const { root, memory } = await setup();
  await writeEventsMarkdown(memory, [fixture("memory-2", "memory-1")]);
  const identity = path.join(root, ".uncamp", "resource-identities.json");
  await writeFile(identity, JSON.stringify({ "resource:web": { kind: "preview-server", ports: [4000] } }));
  const trash = await mkdtemp(path.join(os.tmpdir(), "uncamp-trash-"));
  const old = process.env.UNCAMP_TRASH_ROOT;
  process.env.UNCAMP_TRASH_ROOT = trash;
  try {
    const result = await deleteMemory(root, {
      item_id: "resource:web",
      reason: "user asked",
      sources: ["user: remove this"],
    });
    assert.equal(result.status, "moved_to_trash");
    assert.equal(result.files.length, 2);
    assert.equal(result.trash_destinations.length, 2);
    assert.deepEqual(JSON.parse(await readFile(identity, "utf8")), {});
    assert.deepEqual(await readEvents(memory), []);
    assert.deepEqual(await savedMemory(root, { kind: "preview server", ports: [4000] }), []);
  } finally {
    if (old === undefined) delete process.env.UNCAMP_TRASH_ROOT;
    else process.env.UNCAMP_TRASH_ROOT = old;
  }
});

test("memory deletion refuses without a user source", async () => {
  const { root } = await setup();
  await assert.rejects(
    deleteMemory(root, { item_id: "resource:web", reason: "cleanup", sources: ["observed: no longer needed"] }),
    /user:/,
  );
});
