import test from "node:test";
import assert from "node:assert/strict";
import { mkdtemp, readFile, writeFile, mkdir, stat } from "node:fs/promises";
import os from "node:os";
import path from "node:path";
import { redactText, dumpFrontmatter, loadFrontmatter, SchemaError } from "../core.js";
import { writeEventsMarkdown, readEvents, currentItems } from "../memory.js";
import { normalizeMode, writePreferences, loadPreferences, suppress, isSuppressed } from "../preferences.js";
import { appendEvents } from "../memory.js";
import { loadIndex, upsertProject } from "../projectRoot.js";

const temp = async () => mkdtemp(path.join(os.tmpdir(), "uncamp-test-"));
const item = (eventId = "guidance-1") => ({
  schema_version: 2,
  event_id: eventId,
  event_type: "item_instruction",
  what: { id: "build-output", name: "Build output", kind: "generated build output", location: "/tmp/build" },
  recommendations: [
    {
      situation: "After checks",
      recommendation: "Keep it",
      scope: "This project",
      conditions: ["done"],
      rechecks: ["path"],
      evidence: "scripts/package.js creates it",
      sources: ["scripts/package.js"],
    },
  ],
  claim: "verified",
  agent: { harness: "codex", session_id: "session" },
  project: { id: "fixture", consumers: [] },
  created: { at: "2026-11-28T10:00:00Z", source: "observed" },
  correction_of: null,
});

test("redacts common tokens and round trips frontmatter", () => {
  assert.match(redactText("used sk-secret-token here"), /\[redacted\]/);
  const text = dumpFrontmatter({ event_id: "e1", what: { id: "x" } }, "body");
  const [meta, body] = loadFrontmatter(text);
  assert.deepEqual(meta, { event_id: "e1", what: { id: "x" } });
  assert.equal(body.trim(), "body");
});

test("markdown memory preserves item situations and compare-and-swap revisions", async () => {
  const root = await temp();
  const memory = path.join(root, ".uncamp", "memory");
  await writeEventsMarkdown(memory, [item()]);
  assert.equal((await currentItems(await readEvents(memory)))[0]?.id, "build-output");
  await assert.rejects(writeEventsMarkdown(memory, [{ ...item("stale"), correction_of: null }]), /changed since/);
  await writeEventsMarkdown(memory, [{ ...item("guidance-2"), correction_of: "guidance-1" }]);
  assert.equal((await readEvents(memory)).length, 2);
  assert.equal((await currentItems(await readEvents(memory)))[0]?.event_id, "guidance-2");
});

test("resource guidance rejects missing evidence and unsupported legacy shape", async () => {
  const root = await temp();
  const memory = path.join(root, "memory");
  const missing = item();
  missing.recommendations[0]!.sources = [];
  await assert.rejects(writeEventsMarkdown(memory, [missing]), SchemaError);
  const legacy = { ...item(), schema_version: 1, action: "clean", why: "old" };
  await assert.rejects(writeEventsMarkdown(memory, [legacy]), SchemaError);
});

test("coverage receipts and cleanup proposals keep distinct validated shapes", async () => {
  const root = await temp(),
    memory = path.join(root, "memory");
  const base = {
    schema_version: 1,
    event_id: "review-1",
    event_type: "coverage_receipt",
    what: { id: "p", kind: "project_review", location: "/tmp/project" },
    why: "Inspected current build output",
    claim: "verified",
    agent: { harness: "codex", session_id: "s" },
    project: { id: "p", consumers: ["p"] },
    created: { at: "2026-11-14T10:00:00Z", source: "observed" },
    can_go_when: "not applicable",
    evidence_ids: ["e1"],
    correction_of: null,
    review: { status: "partial", inspected: ["build"], unreviewed: ["containers"] },
  };
  await writeEventsMarkdown(memory, [base]);
  assert.deepEqual((await readEvents(memory))[0]?.review, base.review);
  await assert.rejects(
    writeEventsMarkdown(memory, [{ ...base, event_id: "bad-review", review: { ...base.review, status: "completed" } }]),
    /unreviewed/,
  );
  const proposal = {
    ...base,
    event_id: "proposal",
    event_type: "cleanup_proposal",
    review: undefined,
    proposal: { action: "move_to_trash", reason: "Verified reusable build" },
  };
  delete (proposal as any).review;
  await writeEventsMarkdown(memory, [proposal]);
  assert.deepEqual((await readEvents(memory)).find((e) => e.event_id === "proposal")?.proposal, proposal.proposal);
  await assert.rejects(
    writeEventsMarkdown(memory, [{ ...proposal, event_id: "inferred", claim: "inferred" }]),
    /verified evidence/,
  );
});

test("resource observations require finite readings and explicit attribution", async () => {
  const root = await temp(),
    memory = path.join(root, "memory");
  const event = {
    schema_version: 1,
    event_id: "observation",
    event_type: "resource_observation",
    what: { id: "host", kind: "machine", location: "/tmp/host" },
    why: "Measured once",
    claim: "observed",
    agent: { harness: "codex", session_id: "s" },
    project: { id: "p", consumers: [] },
    created: { at: "2026-11-14T10:00:00Z", source: "observed" },
    can_go_when: "The sample is superseded",
    evidence_ids: ["command-output"],
    correction_of: null,
    resource_observation: {
      scope: "local host",
      observed_at: "2026-11-14T10:00:00Z",
      source: "powermetrics",
      attribution: "host",
      readings: [{ dimension: "cpu", name: "Total CPU", value: 12.5, unit: "percent" }],
    },
  };
  await writeEventsMarkdown(memory, [event]);
  assert.equal((await readEvents(memory))[0]?.resource_observation.readings[0].value, 12.5);
  await assert.rejects(
    writeEventsMarkdown(memory, [
      {
        ...event,
        event_id: "nan",
        resource_observation: {
          ...event.resource_observation,
          readings: [{ ...event.resource_observation.readings[0], value: Infinity }],
        },
      },
    ]),
    /finite numeric/,
  );
});

test("preferences normalize legacy modes and scope suppressions", async () => {
  const root = await temp();
  assert.equal(normalizeMode("discovery"), "record_only");
  await writePreferences(root, { mode: "record_only" });
  assert.equal((await loadPreferences(root)).mode, "record_only");
  await suppress(root, { location: "/tmp/build", whatId: "build-output" });
  assert.equal(await isSuppressed(root, { location: "/tmp/build", whatId: "build-output" }), true);
  assert.equal(await isSuppressed(root, { location: "/tmp/build", whatId: "other" }), false);
});

test("append redacts secrets and project index upsert collapses exact root aliases", async () => {
  const root = await temp();
  const log = path.join(root, "memory.jsonl");
  const e: any = {
    ...item("append-1"),
    schema_version: 1,
    event_type: "artifact",
    what: { id: "a", kind: "build", location: "out", bytes: null, completeness: "known" },
    why: "used sk-secret-token here",
    can_go_when: "when done",
    evidence_ids: ["e1"],
  };
  delete e.recommendations;
  const written = await appendEvents(log, [e]);
  assert.match(written[0]?.why, /\[redacted\]/);
  const index = path.join(root, "index.md");
  const project = { project_id: "fixture", memory_dir: path.join(root, ".uncamp/memory"), roots: [root] };
  await upsertProject(index, project);
  await upsertProject(index, project);
  const doc = await loadIndex(index);
  assert.equal(doc.projects.length, 1);
  assert.equal(doc.projects[0]?.memory_dir, project.memory_dir);
});
