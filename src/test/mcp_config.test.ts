import test from "node:test";
import assert from "node:assert/strict";
import { mkdtemp, mkdir, readFile, writeFile, chmod, rm } from "node:fs/promises";
import os from "node:os";
import path from "node:path";
import { runInstall, runUninstall, stableNodePath } from "../setup.js";

function useTestTrash(t: import("node:test").TestContext, home: string) {
  const old = process.env.UNCAMP_TRASH_ROOT;
  process.env.UNCAMP_TRASH_ROOT = path.join(home, "trash");
  t.after(() => {
    old === undefined ? delete process.env.UNCAMP_TRASH_ROOT : (process.env.UNCAMP_TRASH_ROOT = old);
  });
}

test("Codex, Claude, and Cursor use the shared Node runtime and preserve other MCP entries", async (t) => {
  const home = await mkdtemp(path.join(os.tmpdir(), "uncamp-mcp-config-"));
  const old = { home: process.env.HOME, claude: process.env.UNCAMP_CLAUDE_CLI, trash: process.env.UNCAMP_TRASH_ROOT };
  process.env.HOME = home;
  process.env.UNCAMP_TRASH_ROOT = path.join(home, "trash");
  const stub = path.join(home, "claude-stub");
  await writeFile(stub, "#!/bin/sh\nexit 0\n");
  await chmod(stub, 0o755);
  process.env.UNCAMP_CLAUDE_CLI = stub;
  t.after(async () => {
    old.home === undefined ? delete process.env.HOME : (process.env.HOME = old.home);
    old.claude === undefined ? delete process.env.UNCAMP_CLAUDE_CLI : (process.env.UNCAMP_CLAUDE_CLI = old.claude);
    old.trash === undefined ? delete process.env.UNCAMP_TRASH_ROOT : (process.env.UNCAMP_TRASH_ROOT = old.trash);
    await rm(home, { recursive: true, force: true });
  });
  const cursorConfig = path.join(home, ".cursor", "mcp.json");
  await mkdir(path.dirname(cursorConfig), { recursive: true });
  await writeFile(cursorConfig, JSON.stringify({ mcpServers: { other: { url: "https://example.invalid/mcp" } } }));
  const codexConfig = path.join(home, ".codex", "config.toml");
  await mkdir(path.dirname(codexConfig), { recursive: true });
  const originalToml = '[mcp_servers.other]\nurl = "https://example.invalid/mcp"\n\n[features]\nfoo = true\n';
  await writeFile(codexConfig, originalToml);

  await runInstall(["codex", "claude", "cursor"]);
  await runInstall(["codex", "claude", "cursor"]);
  const cursor = JSON.parse(await readFile(cursorConfig, "utf8"));
  assert.deepEqual(cursor.mcpServers.other, { url: "https://example.invalid/mcp" });
  assert.deepEqual(cursor.mcpServers.project_resources, {
    command: stableNodePath(),
    args: [path.join(home, ".uncamp/runtime/dist/cli.js"), "mcp"],
  });
  const toml = await readFile(codexConfig, "utf8");
  // Codex runs the MCP server from the uncamp plugin, so there is no hand-written [mcp_servers.uncamp] table.
  assert.doesNotMatch(toml, /\[mcp_servers\.uncamp\]/);
  assert.match(toml, /\[mcp_servers\.other\][\s\S]*url = "https:\/\/example\.invalid\/mcp"/);
  const claude = JSON.parse(await readFile(path.join(home, ".uncamp-plugins/marketplace/plugin/.mcp.json"), "utf8"));
  assert.deepEqual(claude.mcpServers.project_resources, {
    command: stableNodePath(),
    args: [path.join(home, ".uncamp/runtime/dist/cli.js"), "mcp"],
  });
  assert.ok((await readFile(path.join(home, ".uncamp/runtime/dist/cli.js"), "utf8")).includes("uncamp"));
  const canonical = (await readFile(path.resolve(process.cwd(), "rules/project-rule.md"), "utf8")).trim();
  for (const rule of [".codex/AGENTS.md", ".claude/CLAUDE.md", ".cursor/rules/uncamp.mdc"])
    assert.ok((await readFile(path.join(home, rule), "utf8")).includes(canonical), rule);

  await runUninstall(["codex", "claude", "cursor"]);
  assert.deepEqual(JSON.parse(await readFile(cursorConfig, "utf8")).mcpServers, {
    other: { url: "https://example.invalid/mcp" },
  });
  assert.equal(await readFile(codexConfig, "utf8"), originalToml);
});

test("a pre-existing custom Cursor uncamp server is preserved alongside the new resource server", async (t) => {
  const home = await mkdtemp(path.join(os.tmpdir(), "uncamp-mcp-conflict-"));
  const old = process.env.HOME;
  process.env.HOME = home;
  useTestTrash(t, home);
  t.after(async () => {
    old === undefined ? delete process.env.HOME : (process.env.HOME = old);
    await rm(home, { recursive: true, force: true });
  });
  const file = path.join(home, ".cursor", "mcp.json");
  await mkdir(path.dirname(file), { recursive: true });
  const original = { mcpServers: { uncamp: { url: "https://custom.invalid/mcp" } } };
  await writeFile(file, JSON.stringify(original));
  await runInstall(["cursor"]);
  const installed = JSON.parse(await readFile(file, "utf8"));
  assert.deepEqual(installed.mcpServers.uncamp, original.mcpServers.uncamp);
  assert.deepEqual(installed.mcpServers.project_resources.args, [path.join(home, ".uncamp/runtime/dist/cli.js"), "mcp"]);
  await runUninstall(["cursor"]);
  assert.deepEqual(JSON.parse(await readFile(file, "utf8")).mcpServers, original.mcpServers);
});

test("Codex replaces an old uncamp MCP table with nested env settings", async (t) => {
  const home = await mkdtemp(path.join(os.tmpdir(), "uncamp-mcp-codex-"));
  const oldHome = process.env.HOME;
  process.env.HOME = home;
  useTestTrash(t, home);
  t.after(async () => {
    oldHome === undefined ? delete process.env.HOME : (process.env.HOME = oldHome);
    await rm(home, { recursive: true, force: true });
  });
  const file = path.join(home, ".codex", "config.toml");
  await mkdir(path.dirname(file), { recursive: true });
  await writeFile(
    file,
    '[mcp_servers.uncamp]\ncommand = "/x/uv"\nargs = ["run", "-m", "trace_runtime.mcp_server"]\n\n[mcp_servers.uncamp.env]\nPYTHONPATH = "/old/skills"\n\n[mcp_servers.other]\ncommand = "other"\n',
  );
  await runInstall(["codex"]);
  const installed = await readFile(file, "utf8");
  assert.doesNotMatch(installed, /\[mcp_servers\.uncamp(?:\.env)?\]/);
  assert.match(installed, /\[mcp_servers\.other\][\s\S]*command = "other"/);
  await runUninstall(["codex"]);
  const removed = await readFile(file, "utf8");
  assert.doesNotMatch(removed, /\[mcp_servers\.uncamp(?:\.env)?\]/);
  assert.match(removed, /\[mcp_servers\.other\][\s\S]*command = "other"/);
});

test("Codex refuses to replace someone else's uncamp MCP server", async (t) => {
  const home = await mkdtemp(path.join(os.tmpdir(), "uncamp-mcp-codex-conflict-"));
  const oldHome = process.env.HOME;
  process.env.HOME = home;
  useTestTrash(t, home);
  t.after(async () => {
    oldHome === undefined ? delete process.env.HOME : (process.env.HOME = oldHome);
    await rm(home, { recursive: true, force: true });
  });
  const file = path.join(home, ".codex", "config.toml");
  await mkdir(path.dirname(file), { recursive: true });
  const original = '[mcp_servers.uncamp]\nurl = "https://custom.invalid/mcp"\n';
  await writeFile(file, original);
  await assert.rejects(runInstall(["codex"]), /already in use/);
  assert.equal(await readFile(file, "utf8"), original);
  await assert.rejects(readFile(path.join(home, ".uncamp/install-manifest.json"), "utf8"));
});

test("Cursor migrates the old Python uncamp MCP entry to project_resources", async (t) => {
  const home = await mkdtemp(path.join(os.tmpdir(), "uncamp-mcp-cursor-"));
  const oldHome = process.env.HOME;
  process.env.HOME = home;
  useTestTrash(t, home);
  t.after(async () => {
    oldHome === undefined ? delete process.env.HOME : (process.env.HOME = oldHome);
    await rm(home, { recursive: true, force: true });
  });
  const file = path.join(home, ".cursor", "mcp.json");
  await mkdir(path.dirname(file), { recursive: true });
  await writeFile(
    file,
    JSON.stringify({
      mcpServers: {
        uncamp: {
          command: "/x/uv",
          args: ["run", "-m", "trace_runtime.mcp_server"],
          env: { PYTHONPATH: "/old/skills" },
        },
      },
    }),
  );
  await runInstall(["cursor"]);
  assert.deepEqual(JSON.parse(await readFile(file, "utf8")).mcpServers, {
    project_resources: {
      command: stableNodePath(),
      args: [path.join(home, ".uncamp/runtime/dist/cli.js"), "mcp"],
    },
  });
  await runUninstall(["cursor"]);
  assert.deepEqual(JSON.parse(await readFile(file, "utf8")).mcpServers, {});
});

test("Cursor refuses to overwrite a custom project_resources server", async (t) => {
  const home = await mkdtemp(path.join(os.tmpdir(), "uncamp-mcp-resource-conflict-"));
  const old = process.env.HOME;
  process.env.HOME = home;
  t.after(async () => {
    old === undefined ? delete process.env.HOME : (process.env.HOME = old);
    await rm(home, { recursive: true, force: true });
  });
  const file = path.join(home, ".cursor", "mcp.json");
  await mkdir(path.dirname(file), { recursive: true });
  const original = { mcpServers: { project_resources: { url: "https://custom.invalid/mcp" } } };
  await writeFile(file, JSON.stringify(original));
  await assert.rejects(runInstall(["cursor"]), /already in use/);
  assert.deepEqual(JSON.parse(await readFile(file, "utf8")), original);
});

test("Claude removes a legacy Python MCP entry and preserves other settings", async (t) => {
  const home = await mkdtemp(path.join(os.tmpdir(), "uncamp-mcp-claude-"));
  const oldHome = process.env.HOME;
  const oldClaude = process.env.UNCAMP_CLAUDE_CLI;
  process.env.HOME = home;
  useTestTrash(t, home);
  const stub = path.join(home, "claude-stub");
  await writeFile(stub, "#!/bin/sh\nexit 0\n");
  await chmod(stub, 0o755);
  process.env.UNCAMP_CLAUDE_CLI = stub;
  t.after(async () => {
    oldHome === undefined ? delete process.env.HOME : (process.env.HOME = oldHome);
    oldClaude === undefined ? delete process.env.UNCAMP_CLAUDE_CLI : (process.env.UNCAMP_CLAUDE_CLI = oldClaude);
    await rm(home, { recursive: true, force: true });
  });
  const file = path.join(home, ".claude.json");
  const original = {
    theme: "dark",
    projects: { "/work/project": { trusted: true } },
    mcpServers: {
      uncamp: { command: "/x/uv", args: ["run", "-m", "trace_runtime.mcp_server"], env: { PYTHONPATH: "/old/skills" } },
    },
  };
  await writeFile(file, JSON.stringify(original));
  await runInstall(["claude"]);
  const migrated = JSON.parse(await readFile(file, "utf8"));
  assert.deepEqual(migrated.theme, original.theme);
  assert.deepEqual(migrated.projects, original.projects);
  assert.equal(migrated.mcpServers, undefined);
  assert.ok(
    (await readFile(path.join(home, ".uncamp-plugins/marketplace/plugin/.mcp.json"), "utf8")).includes("uncamp"),
  );
  await runUninstall(["claude"]);
});

test("an identical pre-existing Cursor entry remains after uncamp uninstall", async (t) => {
  const home = await mkdtemp(path.join(os.tmpdir(), "uncamp-mcp-existing-"));
  const oldHome = process.env.HOME;
  process.env.HOME = home;
  useTestTrash(t, home);
  t.after(async () => {
    oldHome === undefined ? delete process.env.HOME : (process.env.HOME = oldHome);
    await rm(home, { recursive: true, force: true });
  });
  const file = path.join(home, ".cursor", "mcp.json");
  const existing = { command: stableNodePath(), args: [path.join(home, ".uncamp/runtime/dist/cli.js"), "mcp"] };
  await mkdir(path.dirname(file), { recursive: true });
  await writeFile(file, JSON.stringify({ mcpServers: { project_resources: existing } }));
  await runInstall(["cursor"]);
  await runUninstall(["cursor"]);
  assert.deepEqual(JSON.parse(await readFile(file, "utf8")).mcpServers.project_resources, existing);
});
