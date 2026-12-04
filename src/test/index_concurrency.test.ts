import test from "node:test";
import assert from "node:assert/strict";
import { mkdtemp } from "node:fs/promises";
import os from "node:os";
import path from "node:path";
import { loadIndex, upsertProject, removeProject } from "../projectRoot.js";

test("parallel project registrations and removals preserve stable index rows", async () => {
  const root = await mkdtemp(path.join(os.tmpdir(), "uncamp-index-"));
  const index = path.join(root, ".uncamp", "projects.md");
  const stableRoot = path.join(root, "projects", "stable");
  const register = (id: string, projectRoot: string) =>
    upsertProject(index, {
      project_id: id,
      memory_dir: path.join(projectRoot, ".uncamp", "memory"),
      roots: [projectRoot],
    });
  await register("stable", stableRoot);
  await Promise.all(
    Array.from({ length: 6 }, async (_, i) => {
      const name = `p${i}`;
      const projectRoot = path.join(root, "projects", name);
      for (let n = 0; n < 6; n++) {
        await register(name, projectRoot);
        await removeProject(index, projectRoot);
      }
    }),
  );
  const rows = (await loadIndex(index)).projects;
  assert.deepEqual(
    rows.flatMap((row: any) => row.roots),
    [stableRoot],
  );
});
