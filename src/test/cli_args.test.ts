import test from "node:test";
import assert from "node:assert/strict";
import { COMMANDS, UsageError, parseArgs } from "../cliArgs.js";

const run = (...argv: string[]) => parseArgs(argv);

test("every command has its own help, reachable three ways, and help never runs the command", () => {
  for (const name of Object.keys(COMMANDS)) {
    const words = name.split(" ");
    for (const argv of [
      [...words, "--help"],
      [...words, "-h"],
      ["help", ...words],
    ]) {
      const parsed = run(...argv);
      assert.equal(parsed.kind, "help", argv.join(" "));
      assert.ok(parsed.kind === "help" && parsed.text.startsWith(COMMANDS[name].usage), argv.join(" "));
    }
  }
  assert.equal(run().kind, "help");
  assert.equal(run("--help").kind, "help");
  assert.equal(run("project", "--help").kind, "help");
  assert.equal(run("install", "--bogus", "--help").kind, "help");
});

test("version", () => {
  assert.deepEqual(run("--version"), { kind: "version" });
  assert.deepEqual(run("-v"), { kind: "version" });
  assert.throws(() => run("--version", "x"), UsageError);
});

test("install and uninstall accept --host (spaced or =) and --dry-run", () => {
  assert.deepEqual(run("install"), { kind: "run", command: "install", positionals: [], host: undefined, dry: false });
  assert.deepEqual(run("install", "--host", "codex,cursor", "--dry-run"), {
    kind: "run",
    command: "install",
    positionals: [],
    host: "codex,cursor",
    dry: true,
  });
  assert.deepEqual(run("uninstall", "--host=claude"), {
    kind: "run",
    command: "uninstall",
    positionals: [],
    host: "claude",
    dry: false,
  });
});

test("unknown flags, missing values and stray arguments are rejected", () => {
  const bad: string[][] = [
    ["install", "--bogus"],
    ["install", "--hots", "cursor"],
    ["install", "-x"],
    ["install", "--host"],
    ["install", "--host", "--dry-run"],
    ["install", "--host="],
    ["install", "--dry-run=yes"],
    ["install", "--host", "codex", "--host", "cursor"],
    ["install", "extra"],
    ["uninstall", "--yes"],
    ["mcp", "--port", "1"],
    ["mcp", "extra"],
    ["project", "register"],
    ["project", "register", "a", "b"],
    ["project", "register", "a", "--host", "codex"],
    ["project", "setup", "a"],
    ["project", "setup", "--host", "codex"],
    ["project", "remove", "a", "--force"],
    ["project", "frob", "a"],
    ["frobnicate"],
    ["help", "frobnicate"],
  ];
  for (const argv of bad) assert.throws(() => run(...argv), UsageError, argv.join(" "));
});

test("project subcommands and mcp parse", () => {
  assert.deepEqual(run("project", "setup", "/p", "--host", "cursor"), {
    kind: "run",
    command: "project setup",
    positionals: ["/p"],
    host: "cursor",
    dry: false,
  });
  assert.equal(run("project", "register", "/p").kind, "run");
  assert.equal(run("project", "remove", "/p").kind, "run");
  assert.deepEqual(run("mcp"), { kind: "run", command: "mcp", positionals: [], host: undefined, dry: false });
});
