import test from "node:test";
import assert from "node:assert/strict";
import { mkdtemp, mkdir, readFile, writeFile, access, realpath, rm, symlink } from "node:fs/promises";
import os from "node:os";
import path from "node:path";
import { execFileSync } from "node:child_process";
import { runInstall, runUninstall, configureProject, unconfigureProject } from "../setup.js";

test("dry run leaves the home unchanged and rejects removed hosts", async (t) => {
  const home = await mkdtemp(path.join(os.tmpdir(), "uncamp-setup-"));
  const old = process.env.HOME;
  process.env.HOME = home;
  t.after(async () => {
    old === undefined ? delete process.env.HOME : (process.env.HOME = old);
    await rm(home, { recursive: true, force: true });
  });
  const before = await import("node:fs/promises").then(({ readdir }) => readdir(home));
  const preview = await runInstall(["cursor"], true);
  assert.ok(preview.some((action) => action.includes("would install cursor")));
  assert.ok(preview.some((action) => action.includes("session-start context")));
  assert.deepEqual(await import("node:fs/promises").then(({ readdir }) => readdir(home)), before);
  await assert.rejects(runInstall(["gemini"]), /unsupported host/);
});

test("Cursor installation preserves other MCP servers and uninstall removes wiring and reports retained files", async (t) => {
  const home = await mkdtemp(path.join(os.tmpdir(), "uncamp-setup-"));
  const oldHome = process.env.HOME;
  process.env.HOME = home;
  t.after(async () => {
    oldHome === undefined ? delete process.env.HOME : (process.env.HOME = oldHome);
    await rm(home, { recursive: true, force: true });
  });
  const config = path.join(home, ".cursor", "mcp.json");
  await mkdir(path.dirname(config), { recursive: true });
  await writeFile(config, JSON.stringify({ mcpServers: { other: { url: "https://example.invalid/mcp" } } }));
  await runInstall(["cursor"]);
  const runtime = path.join(home, ".uncamp/runtime");
  const stale = path.join(runtime, "dist/obsolete");
  await mkdir(stale);
  await writeFile(path.join(stale, "nested.js"), "obsolete");
  const currentFile = path.join(runtime, "dist/cli.js");
  await writeFile(currentFile, "stale content");
  const refreshed = await runInstall(["cursor"]);
  assert.ok(refreshed.includes(`left in place (no longer part of this version): ${stale}`));
  assert.equal(await readFile(currentFile, "utf8"), await readFile("dist/cli.js", "utf8"));
  assert.equal(await readFile(path.join(stale, "nested.js"), "utf8"), "obsolete");
  await access(path.join(home, ".cursor/plugins/local/uncamp/hooks/uncamp-lifecycle.mjs"));
  const cursorPlugin = JSON.parse(await readFile(path.join(home, ".cursor/plugins/local/uncamp/.cursor-plugin/plugin.json"), "utf8"));
  assert.equal(cursorPlugin.hooks, "./hooks/cursor-hooks.json");
  const installed = JSON.parse(await readFile(config, "utf8"));
  assert.deepEqual(installed.mcpServers.other, { url: "https://example.invalid/mcp" });
  assert.deepEqual(installed.mcpServers.project_resources.args, [path.join(home, ".uncamp/runtime/dist/cli.js"), "mcp"]);
  const manifest = path.join(home, ".uncamp/install-manifest.json");
  const owned = JSON.parse(await readFile(manifest, "utf8")).created as string[];
  const preview = await runUninstall(["cursor"], true);
  for (const rel of owned) assert.ok(preview.includes(`would leave in place: ${path.join(home, rel)}`));
  assert.deepEqual(JSON.parse(await readFile(config, "utf8")), installed);

  const actions = await runUninstall(["cursor"]);
  const after = JSON.parse(await readFile(config, "utf8"));
  assert.deepEqual(after.mcpServers, { other: { url: "https://example.invalid/mcp" } });
  for (const rel of owned) {
    const target = path.join(home, rel);
    await access(target);
    assert.ok(actions.includes(`left in place (move to Trash yourself or ask your agent): ${target}`));
  }
  assert.ok(actions.includes(`left in place (move to Trash yourself or ask your agent): ${manifest} (now empty)`));
  const removed = JSON.parse(await readFile(manifest, "utf8"));
  assert.deepEqual(removed.hosts, []);
  assert.deepEqual(removed.created, []);
  const again = await runUninstall(["cursor"]);
  assert.ok(again.includes("uninstalled cursor"));
  assert.ok(!again.some((line) => line.includes("install-manifest.json")));
  await runInstall(["cursor"]);
  assert.deepEqual(JSON.parse(await readFile(manifest, "utf8")).hosts, ["cursor"]);
});

test("project configure and unconfigure retain user text and maintain opt-out", async (t) => {
  const root = await mkdtemp(path.join(os.tmpdir(), "uncamp-setup-project-"));
  const oldUncampHome = process.env.UNCAMP_HOME;
  process.env.UNCAMP_HOME = path.join(root, "uncamp-home");
  t.after(() => {
    oldUncampHome === undefined ? delete process.env.UNCAMP_HOME : (process.env.UNCAMP_HOME = oldUncampHome);
  });
  const file = path.join(root, "AGENTS.local.md");
  await writeFile(file, "My instructions\n");
  await configureProject(root, ["codex", "cursor"]);
  await configureProject(root, ["codex", "cursor"]);
  const canonical = (await readFile(path.resolve(process.cwd(), "rules/project-rule.md"), "utf8")).trim();
  const managedCursor = await readFile(path.join(root, ".cursor/rules/uncamp.mdc"), "utf8");
  assert.match(managedCursor, new RegExp(canonical.replace(/[.*+?^${}()|[\]\\]/g, "\\$&")));
  await unconfigureProject(root);
  assert.match(await readFile(file, "utf8"), /My instructions/);
  assert.doesNotMatch(await readFile(file, "utf8"), /uncamp-rule:start/);
  const preferences = JSON.parse(await readFile(path.join(root, ".uncamp", "preferences.json"), "utf8"));
  assert.equal(preferences.configured, false);
});

test("project setup ignores local state without untracking previously published files", async () => {
  const root = await mkdtemp(path.join(os.tmpdir(), "uncamp-setup-git-"));
  execFileSync("git", ["init", "-q", root]);
  await writeFile(path.join(root, ".gitignore"), "node_modules/\n");
  const first = await configureProject(root, ["codex"]);
  assert.ok(first.some(line => line.includes("ignored .uncamp/")));
  await configureProject(root, ["codex"]);
  assert.equal((await readFile(path.join(root, ".gitignore"), "utf8")).match(/^\.uncamp\/$/gm)?.length, 1);
  assert.equal(execFileSync("git", ["-C", root, "check-ignore", ".uncamp/preferences.json"], { encoding: "utf8" }).trim(), ".uncamp/preferences.json");
  const shared = path.join(root, ".uncamp/shared/postgres.md");
  await mkdir(path.dirname(shared), { recursive: true });
  await writeFile(shared, "# Postgres\n## Review\nCheck consumers.\n");
  execFileSync("git", ["-C", root, "add", "-f", ".uncamp/shared/postgres.md"]);
  const third = await configureProject(root, ["codex"]);
  assert.ok(third.some(line => line.includes("already tracked .uncamp files remain tracked")));
  assert.equal(execFileSync("git", ["-C", root, "ls-files", ".uncamp"], { encoding: "utf8" }).trim(), ".uncamp/shared/postgres.md");
});

test("project setup refuses a symlinked Git ignore file", async () => {
  const root = await mkdtemp(path.join(os.tmpdir(), "uncamp-setup-git-"));
  execFileSync("git", ["init", "-q", root]);
  const outside = path.join(root, "outside-ignore");
  await writeFile(outside, "user rules\n");
  await symlink(outside, path.join(root, ".gitignore"));
  await assert.rejects(configureProject(root, ["codex"]), /symlinked project \.gitignore/);
  assert.equal(await readFile(outside, "utf8"), "user rules\n");
});

test("install owns only its skill folders, refreshes rule blocks, and backs up changed configs only", async (t) => {
  const home = await mkdtemp(path.join(os.tmpdir(), "uncamp-owned-skills-"));
  const oldHome = process.env.HOME;
  process.env.HOME = home;
  t.after(async () => {
    oldHome === undefined ? delete process.env.HOME : (process.env.HOME = oldHome);
    await rm(home, { recursive: true, force: true });
  });
  const otherSkill = path.join(home, ".agents/skills/my-skill/SKILL.md");
  await mkdir(path.dirname(otherSkill), { recursive: true });
  await writeFile(otherSkill, "user owned\n");
  await mkdir(path.join(home, ".codex"), { recursive: true });
  const ruleFile = path.join(home, ".codex/AGENTS.md");
  await writeFile(ruleFile, "User note\n\n<!-- uncamp-rule:start v=1 -->\nold rule\n<!-- uncamp-rule:end -->\n");
  const config = path.join(home, ".codex/config.toml");
  await writeFile(config, 'model = "x"\n');

  await runInstall(["codex"]);
  const canonical = (await readFile(path.resolve(process.cwd(), "rules/project-rule.md"), "utf8")).trim();
  let ruleText = await readFile(ruleFile, "utf8");
  assert.match(ruleText, /User note/);
  const globalRuleExists = await import("node:fs/promises").then(({ access }) =>
    access(path.join(home, "AGENTS.md"))
      .then(() => true)
      .catch(() => false),
  );
  assert.equal(globalRuleExists, false);
  assert.match(ruleText, new RegExp(canonical.replace(/[.*+?^${}()|[\]\\]/g, "\\$&")));
  assert.equal((ruleText.match(/uncamp-rule:start/g) ?? []).length, 1);
  assert.equal(await readFile(otherSkill, "utf8"), "user owned\n");
  // Codex gets the skills from the uncamp plugin, so nothing is copied into ~/.agents/skills.
  for (const name of ["uncamp", "uncamp-session-end", "uncamp-memory-writer", "uncamp-hygienic-setup"])
    await assert.rejects(access(path.join(home, ".agents/skills", name)));
  assert.ok(
    JSON.parse(
      await readFile(path.join(home, ".uncamp-plugins/marketplace/.agents/plugins/marketplace.json"), "utf8"),
    ).plugins.some((plugin: any) => plugin.name === "uncamp"),
  );
  const configBackups = (await import("node:fs/promises").then(({ readdir }) => readdir(home))).filter((name) =>
    name.includes("uncamp-backup"),
  );
  assert.equal(configBackups.length, 0);

  const beforeBackupCount = (
    await import("node:fs/promises").then(({ readdir }) => readdir(path.dirname(config)))
  ).filter((name) => name.includes("uncamp-backup")).length;
  await runInstall(["codex"]);
  const afterBackupCount = (
    await import("node:fs/promises").then(({ readdir }) => readdir(path.dirname(config)))
  ).filter((name) => name.includes("uncamp-backup")).length;
  assert.equal(afterBackupCount, beforeBackupCount);
  await writeFile(ruleFile, "User note\n\n<!-- uncamp-rule:start v=2.0 -->\nstale\n<!-- uncamp-rule:end -->\n");
  await runInstall(["codex"]);
  ruleText = await readFile(ruleFile, "utf8");
  assert.match(ruleText, new RegExp(canonical.replace(/[.*+?^${}()|[\]\\]/g, "\\$&")));
  assert.doesNotMatch(ruleText, /stale/);
  assert.equal((ruleText.match(/uncamp-rule:start/g) ?? []).length, 1);

  await runUninstall(["codex"]);
  assert.equal(await readFile(otherSkill, "utf8"), "user owned\n");
  assert.equal(
    await import("node:fs/promises").then(({ access }) =>
      access(path.join(home, ".agents/skills"))
        .then(() => true)
        .catch(() => false),
    ),
    true,
  );
});

test("installing one host later keeps the earlier hosts in the manifest", async (t) => {
  const home = await mkdtemp(path.join(os.tmpdir(), "uncamp-setup-"));
  const oldHome = process.env.HOME;
  process.env.HOME = home;
  t.after(async () => {
    oldHome === undefined ? delete process.env.HOME : (process.env.HOME = oldHome);
    await rm(home, { recursive: true, force: true });
  });
  await runInstall(["codex", "cursor"]);
  await runInstall(["cursor"]);
  const manifest = JSON.parse(await readFile(path.join(home, ".uncamp", "install-manifest.json"), "utf8"));
  assert.deepEqual(manifest.hosts, ["codex", "cursor"]);
  await runUninstall();
  await assert.rejects(access(path.join(home, ".agents", "skills", "uncamp")));
});

test("a project Cursor rule is always applied and left in place when emptied", async (t) => {
  const project = await mkdtemp(path.join(os.tmpdir(), "uncamp-cursor-rule-"));
  const home = await mkdtemp(path.join(os.tmpdir(), "uncamp-home-"));
  const oldHome = process.env.HOME;
  const oldUncamp = process.env.UNCAMP_HOME;
  process.env.HOME = home;
  process.env.UNCAMP_HOME = path.join(home, ".uncamp");
  t.after(async () => {
    oldHome === undefined ? delete process.env.HOME : (process.env.HOME = oldHome);
    oldUncamp === undefined ? delete process.env.UNCAMP_HOME : (process.env.UNCAMP_HOME = oldUncamp);
    await rm(project, { recursive: true, force: true });
    await rm(home, { recursive: true, force: true });
  });
  await configureProject(project, ["cursor"]);
  const rule = await readFile(path.join(project, ".cursor/rules/uncamp.mdc"), "utf8");
  assert.match(rule, /^---\n[\s\S]*alwaysApply: true[\s\S]*\n---\n/);
  assert.equal(rule.match(/uncamp-rule:start/g)?.length, 1);
  const file = path.join(await realpath(project), ".cursor/rules/uncamp.mdc");
  const actions = await unconfigureProject(project);
  assert.ok(actions.includes(`left in place (empty rule file; move to Trash yourself or ask your agent): ${file}`));
  assert.doesNotMatch(await readFile(file, "utf8"), /uncamp-rule:start/);
});

test("host opt-outs skip installs from file and environment, and uninstall remains available", async (t) => {
  const home = await mkdtemp(path.join(os.tmpdir(), "uncamp-host-opt-out-"));
  const old = {
    HOME: process.env.HOME,
    UNCAMP_HOME: process.env.UNCAMP_HOME,
    UNCAMP_DISABLED_HOSTS: process.env.UNCAMP_DISABLED_HOSTS,
  };
  process.env.HOME = home;
  process.env.UNCAMP_HOME = path.join(home, ".uncamp");
  delete process.env.UNCAMP_DISABLED_HOSTS;
  t.after(async () => {
    for (const [key, value] of Object.entries(old))
      value === undefined ? delete process.env[key] : (process.env[key] = value);
    await rm(home, { recursive: true, force: true });
  });
  const optOut = path.join(process.env.UNCAMP_HOME, "host-opt-outs.json");
  await mkdir(path.dirname(optOut), { recursive: true });
  await writeFile(optOut, JSON.stringify({ hosts: ["cursor"] }));
  const skipped = (await runInstall(["cursor"], true)).some((action) =>
    action.includes("skipped cursor: ~/.uncamp/host-opt-outs.json"),
  );
  assert.ok(skipped);
  await runInstall(["cursor"]);
  await assert.rejects(access(path.join(home, ".cursor/mcp.json")));
  await writeFile(optOut, JSON.stringify({ hosts: [] }));
  process.env.UNCAMP_DISABLED_HOSTS = " CURSOR ";
  assert.ok((await runInstall(["cursor"])).some((action) => action.includes("skipped cursor:")));
  delete process.env.UNCAMP_DISABLED_HOSTS;
  await writeFile(optOut, JSON.stringify({ hosts: [] }));
  await runInstall(["cursor"]);
  await access(path.join(home, ".cursor/mcp.json"));
  await writeFile(optOut, JSON.stringify({ hosts: ["cursor"] }));
  assert.ok((await runUninstall(["cursor"])).includes("uninstalled cursor"));
});

test("global Cursor uninstall reports and preserves an emptied rule file", async (t) => {
  const home = await mkdtemp(path.join(os.tmpdir(), "uncamp-cursor-uninstall-"));
  const oldHome = process.env.HOME;
  process.env.HOME = home;
  t.after(async () => {
    oldHome === undefined ? delete process.env.HOME : (process.env.HOME = oldHome);
    await rm(home, { recursive: true, force: true });
  });
  const rule = path.join(home, ".cursor/rules/uncamp.mdc");
  await runInstall(["cursor"]);
  const actions = await runUninstall(["cursor"]);
  assert.ok(actions.includes(`left in place (move to Trash yourself or ask your agent): ${rule}`));
  const content = await readFile(rule, "utf8");
  assert.match(content, /alwaysApply: true/);
  assert.doesNotMatch(content, /uncamp-rule:start/);
});

test("upgrading reports and retains legacy skill copies until uninstall releases ownership", async (t) => {
  const home = await mkdtemp(path.join(os.tmpdir(), "uncamp-upgrade-"));
  const oldHome = process.env.HOME;
  process.env.HOME = home;
  t.after(async () => {
    oldHome === undefined ? delete process.env.HOME : (process.env.HOME = oldHome);
    await rm(home, { recursive: true, force: true });
  });
  const old = [".agents/skills/uncamp", ".claude/skills/uncamp-session-end"];
  for (const rel of old) {
    await mkdir(path.join(home, rel), { recursive: true });
    await writeFile(path.join(home, rel, "SKILL.md"), "old copy\n");
  }
  await mkdir(path.join(home, ".claude/skills/my-skill"), { recursive: true });
  await mkdir(path.join(home, ".uncamp"), { recursive: true });
  await writeFile(
    path.join(home, ".uncamp/install-manifest.json"),
    JSON.stringify({ hosts: ["codex", "claude"], created: [...old, ".uncamp/runtime"] }),
  );
  const upgraded = await runInstall(["codex", "claude"]);
  for (const rel of old) {
    const target = path.join(home, rel);
    assert.equal(await readFile(path.join(target, "SKILL.md"), "utf8"), "old copy\n");
    assert.ok(upgraded.includes(`left in place (the plugin now provides these skills; move to Trash yourself or ask your agent): ${target}`));
  }
  await access(path.join(home, ".claude/skills/my-skill"));
  const file = path.join(home, ".uncamp/install-manifest.json");
  const manifest = JSON.parse(await readFile(file, "utf8"));
  for (const rel of old) assert.ok(manifest.created.includes(rel));
  const removed = await runUninstall();
  for (const rel of [...old, ".uncamp-plugins/marketplace", ".uncamp/runtime"]) {
    const target = path.join(home, rel);
    await access(target);
    assert.ok(removed.includes(`left in place (move to Trash yourself or ask your agent): ${target}`));
  }
  assert.deepEqual(JSON.parse(await readFile(file, "utf8")).created, []);
});
