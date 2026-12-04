import test from "node:test";
import assert from "node:assert/strict";
import { mkdtemp, mkdir, readFile, writeFile, access } from "node:fs/promises";
import { spawnSync } from "node:child_process";
import os from "node:os";
import path from "node:path";
import { loadIndex, upsertProject, traceProjectRoot, isProjectUncampDir } from "../projectRoot.js";
import { writeEventsMarkdown, readEvents, currentItems } from "../memory.js";
import { suppress, unsuppress, isSuppressed, loadPreferences, writeMode } from "../preferences.js";
import { loadProjectApprovals } from "../approvals.js";
import { fingerprint, isNeverDelete, isUncampState, moveToTrash, TrashError } from "../trash.js";
import { commandHash } from "../workloads.js";
import { entryDecision, noteIdentity, userConfirmed } from "../guidance.js";
import { decisionMessage, undecided } from "../session.js";

const tmp = () => mkdtemp(path.join(os.tmpdir(), "uncamp-runtime-"));
const event = (id: string, correction_of: string | null = null, approvals: any[] = []) => ({
  schema_version: 2,
  event_id: id,
  event_type: "item_instruction",
  what: { id: "artifact", name: "Artifact", kind: "build output", location: "/workspace/dist" },
  recommendations: [
    {
      situation: "When finished",
      recommendation: "Review exact output before cleanup",
      scope: "This project output",
      conditions: ["build is done"],
      rechecks: ["confirm exact path"],
      evidence: "The build config creates it",
      sources: ["build config"],
    },
  ],
  approvals,
  claim: "verified",
  agent: { harness: "codex", session_id: "test" },
  project: { id: "fixture", consumers: [] },
  created: { at: "2026-01-01T00:00:00Z", source: "discovered" },
  correction_of,
});

test("uncamp index round trips and upsert replaces one project row", async () => {
  const root = await tmp(),
    file = path.join(root, "index.md");
  await upsertProject(file, {
    project_id: "app",
    memory_dir: path.join(root, "app/.uncamp/memory"),
    roots: [path.join(root, "app")],
  });
  await upsertProject(file, {
    project_id: "app",
    memory_dir: path.join(root, "app/.uncamp/memory"),
    roots: [path.join(root, "app")],
  });
  const d = await loadIndex(file);
  assert.equal(d.projects.length, 1);
  assert.equal(d.projects[0].memory_dir, path.join(root, "app/.uncamp/memory"));
});

test("project root resolution ignores a bare ancestor and recognizes project state", async () => {
  const root = await tmp(),
    leaf = path.join(root, "nested", "leaf");
  await mkdir(leaf, { recursive: true });
  await mkdir(path.join(root, ".uncamp"));
  assert.equal(isProjectUncampDir(root), false);
  assert.equal(traceProjectRoot(leaf), leaf);
  await writeFile(path.join(root, ".uncamp/preferences.json"), "{}");
  assert.equal(isProjectUncampDir(root), true);
  assert.equal(traceProjectRoot(leaf), root);
});

test("legacy preferences migrate to uncamp paths and normalize modes", async () => {
  const root = await tmp();
  await mkdir(path.join(root, ".uncamp"), { recursive: true });
  await writeFile(path.join(root, ".uncamp/project-mode.json"), JSON.stringify({ mode: "discovery" }));
  await writeFile(
    path.join(root, ".uncamp/suppressed-items.json"),
    JSON.stringify({ items: [{ location: "/workspace/output" }] }),
  );
  const p = await loadPreferences(root);
  assert.equal(p.mode, "record_only");
  assert.equal(p.suppressed_items[0].location, "/workspace/output");
  await access(path.join(root, ".uncamp/preferences.json"));
});

test("suppression matches exact resource ids or unscoped path prefixes", async () => {
  const root = await tmp();
  await suppress(root, { location: "/repo/build", name: "Build" });
  assert.equal(await isSuppressed(root, { location: "/repo/build/output" }), true);
  assert.equal(await isSuppressed(root, { location: "/repo/builds" }), false);
  await suppress(root, { location: "/repo/file", whatId: "one" });
  assert.equal(await isSuppressed(root, { location: "/repo/file", whatId: "two" }), false);
  await unsuppress(root, { whatId: "one" });
  assert.equal(await isSuppressed(root, { location: "/repo/file", whatId: "one" }), false);
});

test("current items keep only current active guidance and omit suppressed items", async () => {
  const root = await tmp(),
    memory = path.join(root, ".uncamp/memory");
  await writeEventsMarkdown(memory, [
    event("old"),
    { ...event("new", "old"), what: { ...event("new").what, id: "next", location: "/workspace/next" } },
  ]);
  await suppress(root, { location: "/workspace/dist" });
  const rows = await currentItems(await readEvents(memory), root);
  assert.equal(rows.length, 1);
  assert.equal(rows[0]!.id, "next");
});

test("approvals only come from the current memory revision", async () => {
  const root = await tmp(),
    memory = path.join(root, ".uncamp/memory");
  await writeEventsMarkdown(memory, [
    event("first", null, [{ path: "/workspace/dist", fingerprint: "old" }]),
    event("second", "first", []),
  ]);
  assert.deepEqual(await loadProjectApprovals(root), []);
});

test("trash requires consent, exact fingerprint, and refuses protected state", async (t) => {
  const root = await tmp(),
    source = path.join(root, "dist");
  await mkdir(source);
  await writeFile(path.join(source, "out.js"), "build output");
  const original = process.env.UNCAMP_TRASH_ROOT;
  process.env.UNCAMP_TRASH_ROOT = path.join(root, "trash");
  t.after(() => {
    if (original === undefined) delete process.env.UNCAMP_TRASH_ROOT;
    else process.env.UNCAMP_TRASH_ROOT = original;
  });
  const fp = await fingerprint(source);
  await assert.rejects(moveToTrash(root, "dist", fp, { consent: [] }), /approval/);
  await assert.rejects(moveToTrash(root, "dist", fp + "stale"), /fingerprint-mismatch/);
  const destination = await moveToTrash(root, "dist", fp);
  await access(destination);
  await assert.rejects(access(source));
  await assert.rejects(moveToTrash(root, ".uncamp/preferences.json", "missing"), TrashError);
});

test("trash refuses tracked files, suppressed targets, and never-delete paths", async (t) => {
  const root = await tmp(),
    file = path.join(root, "tracked.txt");
  spawnSync("git", ["init", "--quiet", root]);
  await writeFile(file, "tracked");
  spawnSync("git", ["-C", root, "add", "tracked.txt"]);
  const original = process.env.UNCAMP_TRASH_ROOT;
  process.env.UNCAMP_TRASH_ROOT = path.join(root, "trash");
  t.after(() => {
    if (original === undefined) delete process.env.UNCAMP_TRASH_ROOT;
    else process.env.UNCAMP_TRASH_ROOT = original;
  });
  await assert.rejects(moveToTrash(root, "tracked.txt", await fingerprint(file)), /tracked/);
  assert.equal(isNeverDelete(path.join(os.homedir(), "Documents", "note.md")), true);
  assert.equal(isUncampState(path.join(root, ".uncamp", "memory", "a.md")), true);
});

test("record-only mode prevents Trash moves", async (t) => {
  const root = await tmp(),
    file = path.join(root, "out");
  await writeFile(file, "x");
  await writeMode(root, "record_only");
  const old = process.env.UNCAMP_TRASH_ROOT;
  process.env.UNCAMP_TRASH_ROOT = path.join(root, "trash");
  t.after(() => {
    if (old === undefined) delete process.env.UNCAMP_TRASH_ROOT;
    else process.env.UNCAMP_TRASH_ROOT = old;
  });
  await assert.rejects(moveToTrash(root, "out", await fingerprint(file), { mode: "record_only" }), /record-only/);
});

test("resource identity ignores pid, port, and path arguments but distinguishes program arguments", () => {
  const a = commandHash("/opt/bin/node --watch --port 3000 /tmp/a/src/main.js"),
    b = commandHash("node --watch --port 4123 /tmp/b/src/main.js");
  assert.equal(a, b);
  assert.notEqual(a, commandHash("node --watch /tmp/b/src/other.js"));
  assert.equal(commandHash(null), null);
  const generic = noteIdentity({ pid: 0, kind: "process", command: "node --watch" });
  assert.equal(generic.kind, null);
  assert.equal(generic.command, commandHash("node --watch"));
  assert.equal(noteIdentity({ kind: "Dev Server" }).kind, "dev-server");
});

test("saved decision helpers require a user-prefixed source and list undecided workloads", () => {
  assert.equal(userConfirmed(["observed: x", "User: leave it running"]), true);
  assert.equal(userConfirmed(["the user probably wants it"]), false);
  const rows = [
    { pid: 1, reason: "dev server" },
    { pid: 2, decision: { outcome: "stop" } },
  ];
  assert.deepEqual(undecided(rows), [rows[0]]);
  const message = decisionMessage(rows);
  assert.match(message, /1 \(dev server\)/);
  assert.match(message, /uncamp_record_resource_decision/);
  assert.match(message, /user:/);
  assert.deepEqual(
    entryDecision({ recommendations: [{ recommendation: "keep: requested", sources: ["user: leave it"] }] }),
    ["keep", true],
  );
});
