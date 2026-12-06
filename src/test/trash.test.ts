import test from "node:test";
import assert from "node:assert/strict";
import { mkdtemp, mkdir, writeFile, readFile, access } from "node:fs/promises";
import os from "node:os";
import path from "node:path";
import { fingerprint, moveOwnedPathToTrash } from "../trash.js";

test("resource fingerprints change when a file or nested directory changes", async () => {
  const root = await mkdtemp(path.join(os.tmpdir(), "uncamp-fingerprint-"));
  const nested = path.join(root, "a", "b");
  await mkdir(nested, { recursive: true });
  const file = path.join(nested, "item.txt");
  await writeFile(file, "one\n");
  const before = await fingerprint(root);
  assert.match(before, /^dir:/);
  await writeFile(file, "two\n");
  assert.notEqual(await fingerprint(root), before);
  assert.equal(await fingerprint(path.join(root, "missing")), "missing");
});

test("installer-owned paths can be retired to a verified platform Trash destination", async (t) => {
  const root = await mkdtemp(path.join(os.tmpdir(), "uncamp-install-trash-"));
  const old = process.env.UNCAMP_TRASH_ROOT;
  const trash = path.join(root, "trash");
  process.env.UNCAMP_TRASH_ROOT = trash;
  t.after(() => old === undefined ? delete process.env.UNCAMP_TRASH_ROOT : (process.env.UNCAMP_TRASH_ROOT = old));
  const target = path.join(root, "owned-runtime-file");
  await writeFile(target, "installer-owned\n");
  const destination = await moveOwnedPathToTrash(target);
  assert.equal(await readFile(destination, "utf8"), "installer-owned\n");
  await assert.rejects(access(target));
  assert.notEqual(await fingerprint(destination), "missing");
});
