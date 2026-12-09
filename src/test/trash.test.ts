import test from "node:test";
import assert from "node:assert/strict";
import { mkdtemp, mkdir, writeFile, readFile, readdir, rename } from "node:fs/promises";
import os from "node:os";
import path from "node:path";
import { confirmRetired, fingerprint, TrashError } from "../trash.js";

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

test("confirmRetired checks absence at the original and presence at an absolute destination", async () => {
  const root = await mkdtemp(path.join(os.tmpdir(), "uncamp-retirement-"));
  const original = path.join(root, "output");
  const destination = path.join(root, "output-retired");
  await writeFile(original, "artifact");
  await assert.rejects(confirmRetired(original, destination), { name: "TrashError", message: /still in place.*leave it, report it and ask/ });
  await assert.rejects(confirmRetired(original + path.sep, destination), /still in place/);
  await rename(original, destination);
  await confirmRetired(original, destination);
  await assert.rejects(confirmRetired(original, path.join(root, "missing")), /destination is missing/);
  await assert.rejects(confirmRetired(original, "relative"), /absolute path/);
  await assert.rejects(confirmRetired(original, original), /different from and outside/);
  await assert.rejects(confirmRetired(original, path.join(original, "child")), /different from and outside/);
  await assert.rejects(confirmRetired(original, path.join(root, "invalid\0name")), TrashError);
});

test("production sources keep Trash guarantees independent of platform-specific moves", async () => {
  const source = path.resolve("src");
  const entries = await readdir(source, { recursive: true, withFileTypes: true });
  for (const entry of entries) {
    const file = path.join(entry.parentPath, entry.name);
    if (!entry.isFile() || path.relative(source, file).startsWith(`test${path.sep}`)) continue;
    const code = await readFile(file, "utf8");
    if (/trash/i.test(code)) assert.doesNotMatch(code, /process\.platform/, file);
  }
  const code = await readFile(path.join(source, "trash.ts"), "utf8");
  assert.doesNotMatch(code, /swift|process\.platform|UNCAMP_TRASH_ROOT/i);
});
