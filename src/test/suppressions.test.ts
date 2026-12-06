import test from "node:test";
import assert from "node:assert/strict";
import { mkdtemp } from "node:fs/promises";
import os from "node:os";
import path from "node:path";
import { isSuppressed, writePreferences } from "../preferences.js";
test("protected paths match exact boundaries for agent-led native actions", async () => {
  const root = await mkdtemp(path.join(os.tmpdir(), "uncamp-suppress-")),
    target = path.join(root, "scratch.txt");
  await writePreferences(root, {
    suppressedItems: [{ location: target }, { location: "/repo/build", what_id: "old-id" }],
  });
  assert.equal(await isSuppressed(root, { location: target }), true);
  assert.equal(await isSuppressed(root, { location: target + "-other" }), false);
  assert.equal(await isSuppressed(root, { location: "/repo/build" }), true);
});
