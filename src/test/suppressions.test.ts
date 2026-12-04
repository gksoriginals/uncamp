import test from "node:test";
import assert from "node:assert/strict";
import { mkdtemp, writeFile, access } from "node:fs/promises";
import os from "node:os";
import path from "node:path";
import { isSuppressed, loadPreferences, suppress, unsuppress, writeMode } from "../preferences.js";
import { currentItems } from "../memory.js";
import { fingerprint, moveToTrash } from "../trash.js";

test("suppressions round trip with exact ids, path prefixes, and scoped removal", async () => {
  const root = await mkdtemp(path.join(os.tmpdir(), "uncamp-suppress-"));
  await suppress(root, { location: "/tmp/DerivedData", whatId: "builds-1", name: "Build outputs" });
  const rows = (await loadPreferences(root)).suppressed_items;
  assert.equal(rows.length, 1);
  assert.equal(rows[0].location, "/tmp/DerivedData");
  assert.equal(await isSuppressed(root, { location: "/tmp/DerivedData/X", whatId: "builds-1" }), true);
  assert.equal(await isSuppressed(root, { location: "/tmp/DerivedData" }), false);
  assert.equal(await isSuppressed(root, { location: "/tmp/node_modules" }), false);
  await unsuppress(root, { location: "/tmp/DerivedData" });
  assert.deepEqual((await loadPreferences(root)).suppressed_items, []);
});

test("item suppression remains scoped by resource id and matching findings are omitted", async () => {
  const root = await mkdtemp(path.join(os.tmpdir(), "uncamp-suppress-"));
  const location = "/repo/docker-compose.yml";
  await suppress(root, { location, whatId: "compose-api", name: "API policy" });
  assert.equal(await isSuppressed(root, { location, whatId: "compose-api" }), true);
  assert.equal(await isSuppressed(root, { location, whatId: "compose-worker" }), false);
  await unsuppress(root, { whatId: "compose-api" });
  assert.equal(await isSuppressed(root, { location, whatId: "compose-api" }), false);
  await suppress(root, { location: "/tmp/repo/build" });
  const rec = [
    {
      situation: "After use",
      recommendation: "Review resource.",
      scope: "Exact location",
      conditions: [],
      rechecks: [],
      evidence: "Project docs",
      sources: ["docs"],
    },
  ];
  const events = ["/tmp/repo/skills", "/tmp/repo/build"].map((location, i) => ({
    schema_version: 2,
    event_id: `e${i}`,
    event_type: "item_instruction",
    status: "active",
    claim: "observed",
    recommendations: rec,
    agent: { harness: "codex", session_id: "s" },
    project: { id: "p", consumers: [] },
    created: { at: "2026-11-19T00:00:00Z", source: "observed" },
    correction_of: null,
    what: { id: `item-${i}`, name: `Item ${i}`, kind: "artifact", location },
  }));
  assert.deepEqual(
    (await currentItems(events, root)).map((row: any) => row.location),
    ["/tmp/repo/skills"],
  );
});

test("Trash refuses a suppressed target and leaves it in place", async (t) => {
  const root = await mkdtemp(path.join(os.tmpdir(), "uncamp-suppress-trash-"));
  await writeMode(root, "default");
  const target = path.join(root, "scratch.txt");
  await writeFile(target, "x\n");
  await suppress(root, { location: target });
  const old = process.env.UNCAMP_TRASH_ROOT;
  process.env.UNCAMP_TRASH_ROOT = path.join(root, "trash");
  t.after(() => (old === undefined ? delete process.env.UNCAMP_TRASH_ROOT : (process.env.UNCAMP_TRASH_ROOT = old)));
  await assert.rejects(moveToTrash(root, "scratch.txt", await fingerprint(target)), /suppressed/);
  await access(target);
});
