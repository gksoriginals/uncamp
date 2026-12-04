import test from "node:test";
import assert from "node:assert/strict";
import { mkdtemp, mkdir, rm } from "node:fs/promises";
import os from "node:os";
import path from "node:path";
import { getProjectGuidance, recordProjectGuidance, recordProjectOutcome } from "../guidance.js";
import { writePreferences } from "../preferences.js";
import { readEvents } from "../memory.js";

const setup = async () => {
  const root = await mkdtemp(path.join(os.tmpdir(), "uncamp-guidance-"));
  await writePreferences(root, { configured: true });
  return root;
};
const item = (id = "compose") => ({
  id,
  name: "Compose config",
  kind: "development setup",
  location: "/tmp/compose.yaml",
});
const recs = [
  {
    situation: "In Docker",
    recommendation: "Enable polling",
    scope: "Compose environment",
    conditions: ["Container"],
    rechecks: ["Check bind mount"],
    evidence: "Compose uses a bind mount",
    sources: ["compose.yaml"],
  },
  {
    situation: "Natively",
    recommendation: "Use normal watcher",
    scope: "Host Vite",
    conditions: ["Outside Docker"],
    rechecks: ["Check process"],
    evidence: "Vite runs on host",
    sources: ["vite config"],
  },
];
const record = (root: string, overrides: any = {}) =>
  recordProjectGuidance({
    project_path: root,
    item: item(),
    recommendations: recs,
    claim: "verified",
    agent: "codex",
    session_id: "s1",
    ...overrides,
  });

test("guidance catalogue lists every item and situations; fetch returns full recommendations", async () => {
  const root = await setup();
  const first = await record(root);
  await record(root, { item: item("volume"), recommendations: recs.slice(0, 1) });
  const catalogue = await getProjectGuidance(root);
  assert.equal(catalogue.count, 2);
  assert.equal(catalogue.items.length, 0);
  assert.deepEqual(catalogue.catalogue.find((r: any) => r.id === "compose")?.situations, ["In Docker", "Natively"]);
  assert.equal(catalogue.catalogue.find((r: any) => r.id === "compose")?.event_id, first.event_id);
  const detail = await getProjectGuidance(root, ["compose", "unknown"]);
  assert.deepEqual(detail.missing, ["unknown"]);
  assert.deepEqual(detail.items[0]?.recommendations, recs);
  assert.equal((await getProjectGuidance(root, ["absent"])).count, 0);
});

test("guidance location filtering is path scoped and revisions require the latest event", async () => {
  const root = await setup();
  const first = await record(root);
  assert.equal((await getProjectGuidance(root, undefined, "/tmp")).count, 1);
  assert.equal((await getProjectGuidance(root, undefined, "/tmp-other")).count, 0);
  const revised = await record(root, {
    base_event_id: first.event_id,
    recommendations: recs.map((r) => ({ ...r, recommendation: `${r.recommendation} recheck live state` })),
  });
  assert.equal(revised.revision_of, first.event_id);
  assert.equal((await readEvents(path.join(root, ".uncamp", "memory"))).length, 2);
  await assert.rejects(record(root, { base_event_id: first.event_id }), /changed since it was read/);
});

test("moved outcomes require existing destination and absent source, then record idempotently", async () => {
  const root = await setup();
  const trash = path.join(root, "trash", "build");
  const args = {
    project_path: root,
    agent: "claude",
    session_id: "s1",
    item: { id: "build", name: "Build", kind: "output", location: path.join(root, "build") },
    outcome: "moved",
    summary: "Moved the generated output after checks; no consumer remained.",
    evidence: ["source absent", "Trash destination present"],
    trash_destination: trash,
  };
  await assert.rejects(recordProjectOutcome(args), /does not exist/);
  await mkdir(trash, { recursive: true });
  await mkdir(args.item.location);
  await assert.rejects(recordProjectOutcome(args), /still exists/);
  await rm(args.item.location, { recursive: true });
  await assert.rejects(recordProjectOutcome({ ...args, evidence: [] }), /evidence/);
  const result = await recordProjectOutcome(args);
  assert.equal(result.already_recorded, false);
  assert.equal(result.location, args.item.location);
  assert.equal((await recordProjectOutcome(args)).already_recorded, true);
});
