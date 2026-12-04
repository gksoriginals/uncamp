import test from "node:test";
import assert from "node:assert/strict";
import { mkdtemp, mkdir, writeFile } from "node:fs/promises";
import os from "node:os";
import path from "node:path";
import { skillsMayAct, upsertProject } from "../projectRoot.js";
import { writePreferences } from "../preferences.js";
import { isProjectUncampDir } from "../projectRoot.js";

test("obsolete settings files are not project markers", async () => {
  const root = await mkdtemp(path.join(os.tmpdir(), "uncamp-old-project-mode-"));
  await mkdir(path.join(root, ".uncamp"), { recursive: true });
  await writeFile(path.join(root, ".uncamp", "project-mode.json"), "{}\n");
  assert.equal(isProjectUncampDir(root), false);
});

test("skills act only in configured or indexed projects and opt-out takes precedence", async () => {
  const parent = await mkdtemp(path.join(os.tmpdir(), "uncamp-scope-"));
  const root = path.join(parent, "project");
  await mkdir(root);
  const index = path.join(parent, "index.md");
  assert.equal(await skillsMayAct(root, index), false);
  await writePreferences(root, { configured: true });
  assert.equal(await skillsMayAct(root, index), true);
  await writePreferences(root, { configured: false });
  await upsertProject(index, { project_id: "p", memory_dir: path.join(root, ".uncamp", "memory"), roots: [root] });
  assert.equal(await skillsMayAct(root, index), true);
  await mkdir(path.join(root, ".uncamp"), { recursive: true });
  await writeFile(path.join(root, ".uncamp", "opt-out"), "\n");
  assert.equal(await skillsMayAct(root, index), false);
});
