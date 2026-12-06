import test from "node:test";
import assert from "node:assert/strict";
import { TextDiagnostics } from "../presentation.js";
import { mkdtemp, readFile, symlink } from "node:fs/promises";
import os from "node:os";
import path from "node:path";
import { writeMemory, readMemory, prepareMemoryEdit } from "../memory.js";

test("temporary diagnostics isolate scopes and disclose missing full trace usage", () => {
  const meter = new TextDiagnostics();
  meter.add("a", { name: "read" }, { markdown: "🏕️ guidance" });
  const a = meter.read("a");
  assert.equal(a.characters, Array.from(JSON.stringify({ name: "read" }) + JSON.stringify({ markdown: "🏕️ guidance" })).length);
  assert.equal(a.estimated_tokens, Math.ceil(a.characters / 4));
  assert.equal(a.trace_total_tokens, null);
  assert.match(a.footer, /connection\/task only/);
  assert.match(a.footer, /Project resource tools.*estimate.*unavailable/);
  assert.equal(meter.read("b").calls, 0);
  assert.equal(new TextDiagnostics().read("a").calls, 0);
});
test("native memory opening preserves a baseline; agent writes reject stale content and preserve revisions", async () => {
  const root = await mkdtemp(path.join(os.tmpdir(), "uncamp-edit-"));
  await writeMemory(root, "item.md", "# Item\n## After task\nOriginal guidance.");
  const opened = await prepareMemoryEdit(root, "item.md");
  assert.equal(await readFile(opened.path, "utf8"), opened.markdown);
  assert.equal((await readMemory(root, "item.md", opened.baseline_revision)).markdown, opened.markdown);
  await writeMemory(root, "item.md", "# Item\n## After task\nConcurrent correction.", opened.hash);
  await assert.rejects(writeMemory(root, "item.md", "# Item\n## After task\nStale editor text.", opened.hash), /changed/);
  assert.match((await readMemory(root, "item.md")).markdown, /Concurrent correction/);
  const outside = await mkdtemp(path.join(os.tmpdir(), "uncamp-edit-outside-"));
  await symlink(outside, path.join(root, ".uncamp/memory/redirected.md"));
  await assert.rejects(prepareMemoryEdit(root, "redirected.md"), /symlink/);
});
