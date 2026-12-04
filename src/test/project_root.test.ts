import test from "node:test";
import assert from "node:assert/strict";
import { mkdtemp, mkdir, writeFile } from "node:fs/promises";
import os from "node:os";
import path from "node:path";
import { realpathSync } from "node:fs";
import {
  uncampProjectRoot,
  isProjectUncampDir,
  primaryWorktreePath,
  configuredProject,
  projectRoot,
} from "../projectRoot.js";

test("project root ignores global state and bare ancestor, then finds project state", async () => {
  const root = await mkdtemp(path.join(os.tmpdir(), "uncamp-project-root-"));
  const leaf = path.join(root, "nested", "leaf");
  await mkdir(leaf, { recursive: true });
  assert.equal(isProjectUncampDir(root), false);
  await mkdir(path.join(root, ".uncamp"));
  assert.equal(uncampProjectRoot(leaf), realpathSync(leaf));
  await writeFile(path.join(root, ".uncamp", "preferences.json"), "{}");
  assert.equal(isProjectUncampDir(root), true);
  assert.equal(uncampProjectRoot(leaf), realpathSync(root));
});

test("linked worktree resolves to its primary repository", async () => {
  const root = await mkdtemp(path.join(os.tmpdir(), "uncamp-worktree-"));
  const { execFileSync } = await import("node:child_process");
  const main = path.join(root, "main");
  const linked = path.join(root, "linked");
  await mkdir(main);
  execFileSync("git", ["init", "--quiet", main]);
  execFileSync(
    "git",
    [
      "-C",
      main,
      "-c",
      "user.name=Test",
      "-c",
      "user.email=test@example.invalid",
      "commit",
      "--allow-empty",
      "-m",
      "initial",
    ],
    { stdio: "ignore" },
  );
  execFileSync("git", ["-C", main, "worktree", "add", "--detach", linked], { stdio: "ignore" });
  assert.equal(primaryWorktreePath(linked), realpathSync(main));
  await mkdir(path.join(main, ".uncamp"));
  await writeFile(path.join(main, ".uncamp/preferences.json"), '{"configured":true}');
  await mkdir(path.join(linked, "nested"));
  assert.equal(await configuredProject(path.join(linked, "nested")), realpathSync(main));
  await writeFile(path.join(main, ".uncamp/opt-out"), "");
  await assert.rejects(configuredProject(linked), /opted out/);
  await assert.rejects(projectRoot(linked), /opted out/);
});
