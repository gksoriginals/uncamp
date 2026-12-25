import test from "node:test";
import assert from "node:assert/strict";
import { mkdtemp, readFile, mkdir, writeFile, symlink, readdir } from "node:fs/promises";
import os from "node:os";
import path from "node:path";
import { contentHash, listMemory, readMemory, writeMemory, listSharedMemory, readSharedMemory, publishSharedMemory } from "../memory.js";

const temp = () => mkdtemp(path.join(os.tmpdir(), "uncamp-memory-"));
const note =
  "# Postgres\n\n## When the task ends\n\nLeave it running. The user said: ‘keep it between sessions’.\n\n## When configuration changes\n\nRecheck compose.yaml and its consumers.\n";
test("ordinary reads omit revision enumeration while explicit history retains snapshots", async () => {
  const root = await temp();
  const first = await writeMemory(root, "item.md", "# Item\n## After work\nOriginal.");
  await writeMemory(root, "item.md", "# Item\n## After work\nCorrected.", first.hash);
  const current = await readMemory(root, "item.md");
  assert.equal("revisions" in current, false);
  assert.deepEqual((await readMemory(root, "item.md", undefined, true)).revisions, [first.hash]);
  assert.match((await readMemory(root, "item.md", first.hash)).markdown, /Original/);
});
test("resource Markdown retains situations and user confirmation without metadata", async () => {
  const root = await temp();
  await writeMemory(root, "postgres.md", note);
  assert.equal((await readMemory(root, "postgres.md")).markdown, note);
  assert.deepEqual((await listMemory(root)).notes, [
    { name: "postgres.md", title: "Postgres", situations: ["When the task ends", "When configuration changes"] },
  ]);
  assert.equal(await readFile(path.join(root, ".uncamp/memory/postgres.md"), "utf8"), note);
});
test("concurrent revisions preserve one winner, reject stale writes and snapshot old text", async () => {
  const root = await temp(),
    first = await writeMemory(root, "postgres.md", note);
  const results = await Promise.allSettled(
    ["One", "Two"].map((value) => writeMemory(root, "postgres.md", note + value, first.hash)),
  );
  assert.equal(results.filter((x) => x.status === "fulfilled").length, 1);
  assert.equal(results.filter((x) => x.status === "rejected").length, 1);
  assert.equal(
    await readFile(path.join(root, ".uncamp/memory/.history/postgres.md", first.hash + ".md"), "utf8"),
    note,
  );
  assert.equal((await readMemory(root, "postgres.md", first.hash)).markdown, note);
  assert.deepEqual((await readMemory(root, "postgres.md", undefined, true)).revisions, [first.hash]);
  await assert.rejects(readMemory(root, "postgres.md", "../escape"), /revision hash/);
  await assert.rejects(writeMemory(root, "postgres.md", note, first.hash), /changed/);
  await assert.rejects(writeMemory(root, "postgres.md", note), /filename/);
});
test("concurrent creation cannot overwrite another resource; unchanged writes make no history", async () => {
  const root = await temp();
  const results = await Promise.allSettled([note, note + "other"].map((text) => writeMemory(root, "same.md", text)));
  assert.equal(results.filter((x) => x.status === "fulfilled").length, 1);
  const current = await readMemory(root, "same.md");
  await writeMemory(root, "same.md", current.markdown, current.hash);
  await assert.rejects(readdir(path.join(root, ".uncamp/memory/.history")));
});
test("unsafe names, symlink state, frontmatter and missing situations are refused", async () => {
  const root = await temp();
  for (const name of ["../escape.md", "a/b.md", "X.md", ".hidden.md", "x.json"])
    await assert.rejects(writeMemory(root, name, note), /filename/);
  await assert.rejects(writeMemory(root, "x.md", "# Title\nNo situation"), /situation/);
  const outside = await temp();
  await symlink(outside, path.join(root, ".uncamp"));
  await assert.rejects(writeMemory(root, "x.md", note), /symlink/);
  await assert.rejects(listMemory(root), /symlink/);
  assert.deepEqual(await readdir(outside), []);
});
test("legacy files remain untouched and cannot be silently overwritten", async () => {
  const root = await temp(),
    dir = path.join(root, ".uncamp/memory");
  await mkdir(dir, { recursive: true });
  const legacy = "---\nevent_id: old\n---\n";
  await writeFile(path.join(dir, "old.md"), legacy);
  assert.deepEqual((await listMemory(root)).unsupported_files, ["old.md"]);
  await assert.rejects(writeMemory(root, "old.md", note, contentHash(legacy)), /legacy/);
  assert.equal(await readFile(path.join(dir, "old.md"), "utf8"), legacy);
});
test("secrets are redacted in stored prose and revision snapshots", async () => {
  const root = await temp(),
    first = await writeMemory(root, "x.md", "# X\n## After use\nUsed sk-secret-token here");
  assert.match((await readMemory(root, "x.md")).markdown, /\[redacted\]/);
  await writeMemory(root, "x.md", note, first.hash);
  assert.doesNotMatch(
    await readFile(path.join(root, ".uncamp/memory/.history/x.md", first.hash + ".md"), "utf8"),
    /sk-secret-token/,
  );
});

test("publishing copies reviewed guidance without moving or rewriting old memory", async () => {
  const root = await temp();
  const local = await writeMemory(root, "postgres.md", note);
  const proposed = "# Postgres\n\n## When a task needs the database\nCheck the project's compose file and current consumers before deciding whether to start it.\n";
  const published = await publishSharedMemory(root, "postgres.md", proposed, local.hash);
  assert.equal((await readSharedMemory(root, "postgres.md")).markdown, proposed);
  assert.equal((await readMemory(root, "postgres.md")).markdown, note);
  assert.equal((await listSharedMemory(root)).notes[0].name, "postgres.md");
  assert.equal((await listMemory(root)).notes[0].name, "postgres.md");
  assert.equal(published.path, path.join(root, ".uncamp/shared/postgres.md"));
  await assert.rejects(publishSharedMemory(root, "postgres.md", proposed + "Update", local.hash), /read and reconcile/);
  const changed = await writeMemory(root, "postgres.md", note + "Update", local.hash);
  await assert.rejects(publishSharedMemory(root, "postgres.md", proposed, local.hash, published.hash), /local guidance changed/);
  assert.notEqual(changed.hash, local.hash);
});

test("shared guidance requires a local source and rejects recognizable secrets and symlink targets", async () => {
  const root = await temp();
  const local = await writeMemory(root, "postgres.md", note);
  await assert.rejects(publishSharedMemory(root, "missing.md", note, local.hash), /ENOENT/);
  await assert.rejects(publishSharedMemory(root, "postgres.md", "# X\n## Use\nsk-secret-token", local.hash), /recognizable secret/);
  await assert.rejects(publishSharedMemory(root, "postgres.md", "# X\n## Use\nRead /Users/alice/private.db", local.hash), /user-specific home path/);
  const shared = path.join(root, ".uncamp/shared");
  const outside = await temp();
  await symlink(outside, shared);
  await assert.rejects(publishSharedMemory(root, "postgres.md", note, local.hash), /symlink/);
  assert.deepEqual(await readdir(outside), []);
});
