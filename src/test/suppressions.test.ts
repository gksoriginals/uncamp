import test from "node:test";
import assert from "node:assert/strict";
import { mkdtemp, writeFile, access } from "node:fs/promises";
import os from "node:os";
import path from "node:path";
import { isSuppressed, writePreferences } from "../preferences.js";
import { fingerprint, moveToTrash } from "../trash.js";

test("protected paths match exact boundaries and block Trash", async (t) => {
  const root = await mkdtemp(path.join(os.tmpdir(), "uncamp-suppress-")),
    target = path.join(root, "scratch.txt");
  await writeFile(target, "x");
  await writePreferences(root, {
    suppressedItems: [{ location: target }, { location: "/repo/build", what_id: "old-id" }],
  });
  assert.equal(await isSuppressed(root, { location: target }), true);
  assert.equal(await isSuppressed(root, { location: target + "-other" }), false);
  assert.equal(await isSuppressed(root, { location: "/repo/build" }), true);
  const old = process.env.UNCAMP_TRASH_ROOT;
  process.env.UNCAMP_TRASH_ROOT = path.join(root, "trash");
  t.after(() => (old === undefined ? delete process.env.UNCAMP_TRASH_ROOT : (process.env.UNCAMP_TRASH_ROOT = old)));
  await assert.rejects(
    moveToTrash(root, "scratch.txt", await fingerprint(target), { consent: ["scratch.txt"] }),
    /suppressed/,
  );
  await access(target);
});
