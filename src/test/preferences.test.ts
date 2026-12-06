import test from "node:test";
import assert from "node:assert/strict";
import { mkdtemp, readFile } from "node:fs/promises";
import os from "node:os";
import path from "node:path";
import { loadPreferences, preferencesPath, writePreferences } from "../preferences.js";

test("preferences default to unconfigured and update atomically", async () => {
  const root = await mkdtemp(path.join(os.tmpdir(), "uncamp-preferences-"));
  assert.equal((await loadPreferences(root)).configured, false);
  await writePreferences(root, {
    configured: true,
    agents: ["codex"],
    suppressedItems: [{ location: "/workspace/builds" }],
  });
  const saved = JSON.parse(await readFile(preferencesPath(root), "utf8"));
  assert.equal(saved.configured, true);
  assert.deepEqual(saved.suppressed_items, [{ location: "/workspace/builds" }]);
});
