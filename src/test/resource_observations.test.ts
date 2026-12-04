import test from "node:test";
import assert from "node:assert/strict";
import { dumpFrontmatter, loadFrontmatter, validateMemoryEvent, SchemaError } from "../core.js";

const event = (): any => ({
  schema_version: 1,
  event_id: "observation-1",
  event_type: "resource_observation",
  action: "Observed",
  what: {
    id: "build-observation",
    name: "Build observation",
    kind: "resource observation",
    location: "/fixture/project",
    bytes: null,
    completeness: "unknown",
  },
  why: "Measured during one build; not an idle baseline.",
  claim: "observed",
  agent: { harness: "codex", session_id: "s" },
  project: { id: "p", consumers: [] },
  created: { at: "2026-11-21T12:00:00Z", source: "observed" },
  can_go_when: "Newer readings supersede this evidence.",
  evidence_ids: ["measurement"],
  correction_of: null,
  resource_observation: {
    scope: "One build",
    observed_at: "2026-11-21T12:00:00Z",
    source: "native measurement",
    attribution: "host",
    readings: [
      { dimension: "cpu", name: "Average utilization", value: 34.2, unit: "%", qualifier: "average" },
      { dimension: "battery", name: "Power draw", value: 8.1, unit: "W" },
    ],
  },
});

test("resource readings survive frontmatter round trip with explicit attribution", () => {
  const e = event();
  validateMemoryEvent(e);
  const [meta, body] = loadFrontmatter(dumpFrontmatter({ resource_observation: e.resource_observation }, ""));
  assert.deepEqual(meta.resource_observation, e.resource_observation);
  e.resource_observation.attribution = "project_process";
  assert.doesNotThrow(() => validateMemoryEvent(e));
});

test("observations require scope and finite supported readings and belong to their event type", () => {
  const missingScope = event();
  delete missingScope.resource_observation.scope;
  assert.throws(() => validateMemoryEvent(missingScope), /scope/);
  const empty = event();
  empty.resource_observation.readings = [];
  assert.throws(() => validateMemoryEvent(empty), /must not be empty/);
  const invalidDimension = event();
  invalidDimension.resource_observation.readings[0].dimension = "network";
  assert.throws(() => validateMemoryEvent(invalidDimension), /dimension is invalid/);
  const invalidValue = event();
  invalidValue.resource_observation.readings[0].value = NaN;
  assert.throws(() => validateMemoryEvent(invalidValue), /finite/);
  const wrongType = event();
  wrongType.event_type = "setup_change";
  assert.throws(() => validateMemoryEvent(wrongType), /belongs to resource_observation/);
  const attribution = event();
  attribution.resource_observation.attribution = "probably-this-project";
  assert.throws(() => validateMemoryEvent(attribution), SchemaError);
});
