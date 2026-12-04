import test from "node:test";
import assert from "node:assert/strict";
import { mkdtemp, mkdir, writeFile, readFile, symlink } from "node:fs/promises";
import os from "node:os";
import path from "node:path";
import { loadPreferences, preferencesPath, writePreferences } from "../preferences.js";
import { fingerprint, isUncampState, moveToTrash, TrashError } from "../trash.js";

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

test("durable uncamp state is protected while an uncamp tmp child can be trashed with exact fingerprint", async (t) => {
  const root = await mkdtemp(path.join(os.tmpdir(), "uncamp-trash-prefs-"));
  const old = process.env.UNCAMP_TRASH_ROOT;
  process.env.UNCAMP_TRASH_ROOT = path.join(root, "trash");
  t.after(() => (old === undefined ? delete process.env.UNCAMP_TRASH_ROOT : (process.env.UNCAMP_TRASH_ROOT = old)));
  const stateFile = path.join(root, ".uncamp", "preferences.json");
  assert.equal(isUncampState(stateFile), true);
  await assert.rejects(
    moveToTrash(root, ".uncamp/preferences.json", await fingerprint(stateFile), {
      consent: [".uncamp/preferences.json"],
    }),
    /uncamp-state/,
  );
  const tmp = path.join(root, ".uncamp", "tmp");
  await mkdir(tmp, { recursive: true });
  const target = path.join(tmp, "fixture.txt");
  await writeFile(target, "temporary fixture\n");
  const dest = await moveToTrash(root, ".uncamp/tmp/fixture.txt", await fingerprint(target), {
    consent: [".uncamp/tmp/fixture.txt"],
  });
  assert.equal(await readFile(dest, "utf8"), "temporary fixture\n");
  const keepFile = path.join(tmp, "keep.txt");
  await writeFile(keepFile, "never touch\n");
  await assert.rejects(
    moveToTrash(root, ".uncamp/tmp/keep.txt", await fingerprint(keepFile), {
      consent: [".uncamp/tmp/keep.txt"],
      neverTouch: [keepFile],
    }),
    /never-delete/,
  );
});

test("uncamp tmp root and a symlink to durable state remain protected", async () => {
  const root = await mkdtemp(path.join(os.tmpdir(), "uncamp-trash-link-"));
  const tmp = path.join(root, ".uncamp", "tmp");
  await mkdir(tmp, { recursive: true });
  const durable = path.join(root, ".uncamp", "preferences.json");
  await writeFile(durable, "{}\n");
  await symlink(durable, path.join(tmp, "prefs-link"));
  for (const relative of [".uncamp/tmp", ".uncamp/tmp/prefs-link"])
    await assert.rejects(
      moveToTrash(root, relative, await fingerprint(path.join(root, relative)), { consent: [relative] }),
      TrashError,
    );
});
