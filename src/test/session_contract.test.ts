import test from "node:test";
import assert from "node:assert/strict";
import { mkdtemp } from "node:fs/promises";
import os from "node:os";
import path from "node:path";
import { isEphemeralRoot, defaultIndexPath, loadIndex, upsertProject } from "../projectRoot.js";

test("concurrent project index updates preserve every row", async () => {
  const root = await mkdtemp(path.join(os.tmpdir(), "uncamp-contract-"));
  const index = path.join(root, "index.md");
  await Promise.all(
    ["alpha", "beta"].map(async (project_id) => {
      for (let i = 0; i < 20; i++)
        await upsertProject(index, {
          project_id,
          memory_dir: path.join(root, "memory"),
          roots: [path.join(root, project_id)],
        });
    }),
  );
  assert.deepEqual(new Set((await loadIndex(index)).projects.map((row: any) => row.id)), new Set(["alpha", "beta"]));
});

test("ephemeral roots are recognized and omitted from the user project index", async (t) => {
  assert.equal(isEphemeralRoot("/tmp/clone"), true);
  assert.equal(isEphemeralRoot("/private/tmp/clone"), true);
  assert.equal(isEphemeralRoot("/var/folders/xx/clone"), true);
  const home = await mkdtemp(path.join(os.tmpdir(), "uncamp-home-"));
  const old = process.env.UNCAMP_HOME;
  process.env.UNCAMP_HOME = home;
  t.after(() => (old === undefined ? delete process.env.UNCAMP_HOME : (process.env.UNCAMP_HOME = old)));
  await upsertProject(defaultIndexPath(), {
    project_id: "throwaway",
    memory_dir: path.join(home, "memory"),
    roots: ["/tmp/throwaway"],
  });
  assert.deepEqual((await loadIndex(defaultIndexPath())).projects, []);
  await upsertProject(defaultIndexPath(), {
    project_id: "real",
    memory_dir: path.join(home, "memory"),
    roots: ["/Users/example/real"],
  });
  assert.deepEqual(
    (await loadIndex(defaultIndexPath())).projects.map((row: any) => row.id),
    ["real"],
  );
});
