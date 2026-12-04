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

test("port lookup requires a unique listener and does not infer a resource kind", async () => {
  const { listeningPid } = await import("../workloads.js");
  assert.equal(
    listeningPid(4312, () => "4242\n4242\n"),
    4242,
  );
  assert.throws(() => listeningPid(4312, () => ""), /nothing is listening/);
  assert.throws(() => listeningPid(4312, () => "4242\n4243\n"), /several processes/);
});

test("stopping a noted tree verifies its captured descendants and leaves another process alone", async (t) => {
  const { spawn } = await import("node:child_process");
  const { processFact, stopProcess } = await import("../workloads.js");
  const script = `const {spawn}=require('node:child_process');const child=spawn(process.execPath,['-e','setInterval(()=>{},1000)'],{stdio:'ignore'});console.log(child.pid);setInterval(()=>{},1000);`;
  const parent = spawn(process.execPath, ["-e", script], { stdio: ["ignore", "pipe", "ignore"] });
  const stranger = spawn(process.execPath, ["-e", "setInterval(()=>{},1000)"], { stdio: "ignore" });
  const data = new Promise<Buffer>((resolve) => parent.stdout!.once("data", resolve));
  const expected = processFact(parent.pid!)!;
  t.after(() => {
    parent.kill();
    stranger.kill();
  });
  const childPid = Number(String(await data).trim()),
    childIdentity = processFact(childPid)!;
  t.after(() => {
    if (childIdentity && processFact(childPid) && identityMatches(processFact(childPid)!, childIdentity))
      process.kill(childPid, "SIGTERM");
  });
  assert.ok(expected);
  const result = stopProcess(parent.pid!, 1, expected);
  assert.equal(result.gone, true);
  assert.ok(result.also_stopped.includes(childPid));
  assert.equal(processFact(childPid)?.state.startsWith("Z") ?? true, true);
  process.kill(stranger.pid!, 0);
});
