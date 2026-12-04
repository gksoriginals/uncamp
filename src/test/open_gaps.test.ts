import test from "node:test";
import assert from "node:assert/strict";
import { mkdtemp, mkdir, writeFile } from "node:fs/promises";
import os from "node:os";
import path from "node:path";
import { fingerprint } from "../trash.js";

test("directory fingerprints change after nested and late-sample edits", async () => {
  const root = await mkdtemp(path.join(os.tmpdir(), "uncamp-fingerprint-"));
  const nested = path.join(root, "a", "b");
  await mkdir(nested, { recursive: true });
  const file = path.join(nested, "item.txt");
  await writeFile(file, "one\n");
  const before = await fingerprint(root);
  assert.match(before, /^dir:/);
  await writeFile(file, "two\n");
  assert.notEqual(await fingerprint(root), before);

  const many = path.join(root, "many");
  await mkdir(many);
  for (let i = 0; i < 1100; i++) await writeFile(path.join(many, `f${String(i).padStart(5, "0")}.txt`), "x\n");
  const sampled = await fingerprint(many);
  await writeFile(path.join(many, "f01099.txt"), "changed past sample\n");
  assert.notEqual(await fingerprint(many), sampled);
});
