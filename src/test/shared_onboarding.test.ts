import test from "node:test";
import assert from "node:assert/strict";
import { mkdtemp, readFile, writeFile, symlink, mkdir } from "node:fs/promises";
import os from "node:os";
import path from "node:path";
import { ensureSharedOnboarding } from "../sharedOnboarding.js";

test("shared onboarding preserves user instructions and is idempotent", async () => {
  const root = await mkdtemp(path.join(os.tmpdir(), "uncamp-shared-rule-"));
  await writeFile(path.join(root, "AGENTS.md"), "Project rules\n");
  assert.equal((await ensureSharedOnboarding(root)).length, 3);
  assert.match(await readFile(path.join(root, "AGENTS.md"), "utf8"), /^Project rules\n/);
  assert.match(await readFile(path.join(root, "AGENTS.md"), "utf8"), /Would you like me to install Uncamp/);
  assert.deepEqual(await ensureSharedOnboarding(root), []);
});

test("shared onboarding refuses symlinked instruction paths", async () => {
  const root = await mkdtemp(path.join(os.tmpdir(), "uncamp-shared-rule-"));
  const outside = path.join(root, "outside");
  await writeFile(outside, "Private\n");
  await symlink(outside, path.join(root, "AGENTS.md"));
  await assert.rejects(ensureSharedOnboarding(root), /symlinked project instruction/);
  assert.equal(await readFile(outside, "utf8"), "Private\n");
});

test("existing custom Cursor rule blocks onboarding before changing other instructions", async () => {
  const root = await mkdtemp(path.join(os.tmpdir(), "uncamp-shared-rule-"));
  await writeFile(path.join(root, "AGENTS.md"), "User rules\n");
  await mkdir(path.join(root, ".cursor/rules"), { recursive: true });
  await writeFile(path.join(root, ".cursor/rules/uncamp-shared.mdc"), "User Cursor rule\n");
  await assert.rejects(ensureSharedOnboarding(root), /already owns Cursor rule/);
  assert.equal(await readFile(path.join(root, "AGENTS.md"), "utf8"), "User rules\n");
});
