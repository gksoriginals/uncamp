import test from "node:test";
import assert from "node:assert/strict";
import { identityMatches, type ProcessFact } from "../workloads.js";

test("a zombie process does not match a live workload identity", () => {
  const expected: ProcessFact = {
    pid: 42,
    ppid: 1,
    pgid: 42,
    started_at: "Mon Dec  1 12:00:00 2026",
    command: "/usr/bin/sleep 300",
    state: "S",
  };
  const zombie = { ...expected, state: "Z+" };

  assert.equal(identityMatches(zombie, expected), false);
});
