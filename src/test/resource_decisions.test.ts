import test from "node:test";
import assert from "node:assert/strict";
import { commandHash, listeningPid } from "../workloads.js";
import { entryDecision, noteIdentity, userConfirmed } from "../guidance.js";
import { decisionMessage, undecided } from "../session.js";

test("decision prompts and user-confirmed source checks preserve the end-of-task rule", () => {
  const rows = [
    { pid: 1, reason: "dev server" },
    { pid: 2, decision: { outcome: "stop" } },
  ];
  assert.deepEqual(undecided(rows), [rows[0]]);
  const message = decisionMessage(undecided(rows));
  assert.match(message, /1 \(dev server\)/);
  assert.match(message, /uncamp_record_resource_decision/);
  assert.match(message, /user:/);
  assert.equal(userConfirmed(["observed: x", "User: leave it running"]), true);
  assert.equal(userConfirmed(["the user probably wants it", "observed: serves"]), false);
  assert.deepEqual(
    entryDecision({ recommendations: [{ recommendation: "keep: user asked", sources: ["user: leave it"] }] }),
    ["keep", true],
  );
  assert.deepEqual(entryDecision({ recommendations: [{ recommendation: "stop: done", sources: ["observed: x"] }] }), [
    "stop",
    false,
  ]);
});

test("command identities ignore process-specific paths and ports but retain program arguments", () => {
  const a = commandHash("/opt/bin/node --watch --port 3000 /tmp/a/src/main.js");
  const b = commandHash("node --watch --port 4123 /tmp/b/src/main.js");
  assert.equal(a, b);
  assert.notEqual(a, commandHash("node --watch /tmp/b/src/other.js"));
  assert.equal(commandHash(null), null);
  assert.equal(noteIdentity({ pid: 0, kind: "process", command: "node --watch" }).kind, null);
  assert.equal(noteIdentity({ kind: "Dev Server" }).kind, "dev-server");
});

test("a listening port resolves a unique pid and reports absent or ambiguous listeners", () => {
  const calls: any[] = [];
  const runner = (_command: string, args: string[], options: any) => {
    calls.push({ args, options });
    return "4242\n";
  };
  assert.equal(listeningPid(4312, runner), 4242);
  assert.deepEqual(calls[0]?.args, ["-nP", "-iTCP:4312", "-sTCP:LISTEN", "-t"]);
  assert.throws(() => listeningPid(4312, () => ""), /nothing is listening/);
  assert.throws(() => listeningPid(4312, () => "4242\n4243\n"), /several processes listen/);
});
