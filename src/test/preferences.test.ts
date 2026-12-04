import test from "node:test";
import assert from "node:assert/strict";
import { mkdtemp, mkdir, writeFile, readFile, symlink } from "node:fs/promises";
import os from "node:os";
import path from "node:path";
import { currentItems } from "../memory.js";
import { loadPreferences, preferencesPath, readMode, suppress, writeMode } from "../preferences.js";
import { fingerprint, isUncampState, moveToTrash, TrashError } from "../trash.js";

test("legacy preferences migrate and suppression writes durable preferences", async () => {
  const root = await mkdtemp(path.join(os.tmpdir(), "uncamp-preferences-"));
  const state = path.join(root, ".uncamp");
  await mkdir(state);
  await writeFile(path.join(state, "project-mode.json"), JSON.stringify({ mode: "full" }));
  await writeFile(
    path.join(state, "suppressed-items.json"),
    JSON.stringify({ items: [{ location: "/workspace/builds", name: "Build outputs" }] }),
  );
  const prefs = await loadPreferences(root);
  assert.equal(prefs.mode, "default");
  assert.equal(prefs.suppressed_items[0].location, "/workspace/builds");
  assert.equal(await readMode(root), "default");
  await suppress(root, { location: "/workspace/skills", name: "Skills" });
  const saved = JSON.parse(await readFile(preferencesPath(root), "utf8"));
  assert.equal(saved.suppressed_items.at(-1).location, "/workspace/skills");
});

test("durable uncamp state is protected while an uncamp tmp child can be trashed with exact fingerprint", async (t) => {
  const root = await mkdtemp(path.join(os.tmpdir(), "uncamp-trash-prefs-"));
  await writeMode(root, "default");
  const old = process.env.UNCAMP_TRASH_ROOT;
  process.env.UNCAMP_TRASH_ROOT = path.join(root, "trash");
  t.after(() => (old === undefined ? delete process.env.UNCAMP_TRASH_ROOT : (process.env.UNCAMP_TRASH_ROOT = old)));
  const stateFile = path.join(root, ".uncamp", "preferences.json");
  assert.equal(isUncampState(stateFile), true);
  await assert.rejects(moveToTrash(root, ".uncamp/preferences.json", await fingerprint(stateFile)), /uncamp-state/);
  const tmp = path.join(root, ".uncamp", "tmp");
  await mkdir(tmp, { recursive: true });
  const target = path.join(tmp, "fixture.txt");
  await writeFile(target, "temporary fixture\n");
  const dest = await moveToTrash(root, ".uncamp/tmp/fixture.txt", await fingerprint(target));
  assert.equal(await readFile(dest, "utf8"), "temporary fixture\n");
  const keepFile = path.join(tmp, "keep.txt");
  await writeFile(keepFile, "never touch\n");
  await assert.rejects(
    moveToTrash(root, ".uncamp/tmp/keep.txt", await fingerprint(keepFile), { neverTouch: [keepFile] }),
    /never-delete/,
  );
  assert.deepEqual(await currentItems([], root), []);
});

test("uncamp tmp root and a symlink to durable state remain protected", async (t) => {
  const root = await mkdtemp(path.join(os.tmpdir(), "uncamp-trash-link-"));
  await writeMode(root, "default");
  const tmp = path.join(root, ".uncamp", "tmp");
  await mkdir(tmp, { recursive: true });
  const durable = path.join(root, ".uncamp", "preferences.json");
  await writeFile(durable, "{}\n");
  await symlink(durable, path.join(tmp, "prefs-link"));
  for (const relative of [".uncamp/tmp", ".uncamp/tmp/prefs-link"])
    await assert.rejects(moveToTrash(root, relative, await fingerprint(path.join(root, relative))), TrashError);
});
