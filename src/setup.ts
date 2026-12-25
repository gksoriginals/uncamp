import { cp, mkdir, readFile, readdir, writeFile, copyFile, access, lstat } from "node:fs/promises";
import { existsSync } from "node:fs";
import path from "node:path";
import os from "node:os";
import { spawnSync, execFileSync } from "node:child_process";
import { writePreferences } from "./preferences.js";
import {
  CURSOR_FRONTMATTER,
  MCP_SERVER_NAME,
  PLUGIN_DIR,
  RULE_RE,
  SKILLS,
  canonicalRule,
  claudeMarketplace,
  codexMarketplace,
  mcpServers,
  packageRoot,
  ruleBlock,
} from "./scripts/sync.js";
import { projectRoot, uncampProjectRoot } from "./projectRoot.js";
import { backupBeforeEdit } from "./install/config.js";
import { readManifest, writeManifest } from "./install/manifest.js";
import { validateHosts } from "./install/hosts.js";
import { atomicWriteText, SchemaError } from "./core.js";

// How each host gets uncamp (verified host by host; see docs/engineering.md, "Install surfaces"):
// - Claude Code: the uncamp plugin (skills + MCP + session-start context) from a local marketplace, plus the
//   always-on rule in ~/.claude/CLAUDE.md, because a plugin cannot add always-loaded instructions.
// - Codex: the uncamp plugin (skills + MCP + session-start context) from the same local marketplace, plus the
//   rule in ~/.codex/AGENTS.md. Hook execution is subject to Codex's plugin trust review.
// - Cursor: the local plugin supplies the rule; MCP (~/.cursor/mcp.json), skills
//   (~/.cursor/skills) and the rule copy (~/.cursor/rules/uncamp.mdc) remain in the home folder for the CLI.
const hosts = ["codex", "claude", "cursor"];
const marketplace = (nightly: boolean) => nightly ? ".uncamp-plugins/nightly" : ".uncamp-plugins/marketplace";
const runtimeDir = (nightly: boolean) => nightly ? ".uncamp/nightly/runtime" : ".uncamp/runtime";
async function isNightly(source: string) {
  return /-nightly\./.test(JSON.parse(await readFile(path.join(source, "package.json"), "utf8")).version);
}
const MARKET_NAME = "uncamp-local";
const PLUGIN_ID = `uncamp@${MARKET_NAME}`;
const CURSOR_PLUGIN = ".cursor/plugins/local/uncamp";
const CURSOR_SKILLS = ".cursor/skills";
// Earlier versions copied skills into these folders for Claude Code and Codex; the plugin now provides them.
const LEGACY_SKILL_ROOTS: Record<string, string> = { claude: ".claude/skills", codex: ".agents/skills" };
const RULE_FILES: Record<string, string> = {
  codex: ".codex/AGENTS.md",
  claude: ".claude/CLAUDE.md",
  cursor: ".cursor/rules/uncamp.mdc",
};
const home = () => process.env.HOME || os.homedir();
const root = packageRoot;
const exists = async (file: string) => {
  try {
    await access(file);
    return true;
  } catch {
    return false;
  }
};
async function readJson(file: string) {
  try {
    return JSON.parse(await readFile(file, "utf8"));
  } catch {
    return {};
  }
}
async function writeJson(file: string, data: any) {
  await mkdir(path.dirname(file), { recursive: true });
  await writeFile(file, JSON.stringify(data, null, 2) + "\n");
}
async function reportLeftInPlace(file: string, actions: string[], dry: boolean, note = "") {
  if (!(await exists(file))) return;
  const label = dry ? "would leave in place" : "left in place (move to Trash yourself or ask your agent)";
  actions.push(`${label}: ${file}${note}`);
}

/** True when a rule file holds nothing but optional frontmatter. */
function onlyFrontmatter(text: string): boolean {
  return !text.replace(/^---\n[\s\S]*?\n---\n?/, "").trim();
}

async function editRule(file: string, remove = false, source = root()) {
  let old = "";
  try {
    old = await readFile(file, "utf8");
  } catch {}
  const block = ruleBlock(await canonicalRule(source));
  let next = remove
    ? old.replace(new RegExp(RULE_RE.source + "\\n?", "g"), "").trimEnd() + "\n"
    : RULE_RE.test(old)
      ? old.replace(RULE_RE, block)
      : `${old.trimEnd()}${old.trim() ? "\n\n" : ""}${block}\n`;
  if (!remove && file.endsWith(".mdc") && !old.trim()) next = `${CURSOR_FRONTMATTER}\n${block}\n`;
  if (!old && remove) next = old;
  if (next !== old) {
    const backup = await backupBeforeEdit(file);
    await mkdir(path.dirname(file), { recursive: true });
    await writeFile(file, next);
    return { changed: true, backup };
  }
  return { changed: false, backup: undefined };
}
async function applyRule(file: string, actions: string[], remove = false, source = root()) {
  const result = await editRule(file, remove, source);
  if (result.changed) actions.push(`edited ${file}${result.backup ? `; backup: ${result.backup}` : ""}`);
}
/**
 * The node binary for MCP entries. A Homebrew Cellar path names one node version and breaks on upgrade,
 * so prefer the stable `opt` link for the same formula when it exists.
 */
export function stableNodePath(execPath = process.execPath): string {
  const match = execPath.match(/^(.*)\/Cellar\/([^/]+)\/[^/]+\/bin\/node$/);
  if (match) {
    const stable = path.join(match[1], "opt", match[2], "bin", "node");
    if (existsSync(stable)) return stable;
  }
  return execPath;
}
const mcpConfig = (cli: string) => ({ command: stableNodePath(), args: [cli, "mcp"] });
function removeTomlSection(text: string, header: string) {
  let skip = false;
  const kept = text.split(/\r?\n/).filter((line) => {
    const section = line.match(/^\[([^\]]+)\]$/)?.[1];
    if (section) skip = section === header || section.startsWith(`${header}.`);
    return !skip;
  });
  return (
    kept
      .join("\n")
      .replace(/\n{3,}/g, "\n\n")
      .trimEnd() + "\n"
  );
}
function tomlSection(text: string, header: string) {
  let active = false;
  const selected: string[] = [];
  for (const line of text.split(/\r?\n/)) {
    const section = line.match(/^\[([^\]]+)\]$/)?.[1];
    if (section) active = section === header || section.startsWith(`${header}.`);
    if (active) selected.push(line);
  }
  return selected.join("\n");
}
function isLegacyMcp(entry: any) {
  return (
    Array.isArray(entry?.args) &&
    entry.args.some((arg: string) => typeof arg === "string" && arg.includes("trace_runtime.mcp_server"))
  );
}
async function copySkills(
  source: string,
  destinationRoot: string,
  created: Set<string>,
  previouslyCreated: Set<string>,
  actions: string[],
  host: string,
) {
  await mkdir(destinationRoot, { recursive: true });
  for (const skill of SKILLS) {
    const destination = path.join(destinationRoot, skill);
    const existed = await exists(destination);
    const relative = path.relative(home(), destination);
    if (existed && !previouslyCreated.has(relative)) {
      actions.push(`left pre-existing skill unchanged: ${destination}`);
      continue;
    }
    await cp(path.join(source, PLUGIN_DIR, "skills", skill), destination, { recursive: true, force: true });
    created.add(relative);
    actions.push(`copied ${host} skill ${skill} -> ${destination}`);
  }
}
async function configEdit(file: string, next: string, actions: string[]) {
  let before = "";
  try {
    before = await readFile(file, "utf8");
  } catch {}
  if (next === before) return false;
  const backup = await backupBeforeEdit(file);
  await mkdir(path.dirname(file), { recursive: true });
  await writeFile(file, next);
  actions.push(`edited ${file}${backup ? `; backup: ${backup}` : ""}`);
  return true;
}
// Dependencies sit in the package's own node_modules in a checkout or a global install, and beside the package
// (hoisted into the parent node_modules) when it runs from npx or a local install.
async function copyDependencies(source: string, destination: string) {
  const own = path.join(source, "node_modules");
  if (await exists(own)) {
    // The runtime imports packages directly and does not use npm's command links.
    await cp(own, destination, {
      recursive: true,
      force: true,
      verbatimSymlinks: true,
      filter: item => item !== path.join(own, ".bin"),
    });
    return;
  }
  const parent = path.dirname(source);
  if (path.basename(parent) !== "node_modules") throw new Error(`uncamp dependencies not found near ${source}`);
  const self = path.basename(source);
  await cp(parent, destination, {
    recursive: true,
    force: true,
    verbatimSymlinks: true,
    filter: (item) => {
      const first = path.relative(parent, item).split(path.sep)[0];
      return first !== self && first !== ".bin" && first !== ".package-lock.json";
    },
  });
}
/** Report only the outermost stale paths, without traversing dependency trees. */
async function reportStaleEntries(
  destination: string,
  copiedTrees: Record<string, string>,
  expectedFiles: string[],
  actions: string[],
) {
  const stale: string[] = [];
  async function visit(dir: string, relative: string, source?: string) {
    const expected = source ? new Set(await readdir(source)) : undefined;
    const entries = await readdir(dir, { withFileTypes: true });
    for (const entry of entries.sort((a, b) => a.name.localeCompare(b.name))) {
      if (entry.name === "node_modules") continue;
      const child = path.join(relative, entry.name);
      const target = path.join(dir, entry.name);
      if (expectedFiles.includes(child)) continue;
      const copied = Object.hasOwn(copiedTrees, child) ? copiedTrees[child]
        : expected?.has(entry.name) ? path.join(source!, entry.name) : undefined;
      if (copied) {
        if (entry.isDirectory()) await visit(target, child, copied);
      } else if (entry.isDirectory() && expectedFiles.some(file => file.startsWith(child + path.sep))) {
        await visit(target, child);
      } else {
        stale.push(target);
      }
    }
  }
  await visit(destination, "");
  if (stale.length) {
    const limit = 10;
    const paths = stale.slice(0, limit).join(", ");
    const more = stale.length > limit ? ` and ${stale.length - limit} more` : "";
    actions.push(`left in place (no longer part of this version): ${paths}${more}`);
  }
}

async function copyTrees(trees: Record<string, string>, destination: string, expectedFiles: string[], actions: string[]) {
  await mkdir(destination, { recursive: true });
  for (const [relative, source] of Object.entries(trees))
    await cp(source, path.join(destination, relative), { recursive: true, force: true });
  await reportStaleEntries(destination, trees, expectedFiles, actions);
}

async function installRuntime(source: string, runtime: string, actions: string[]) {
  const trees = Object.fromEntries(["dist", "rules", PLUGIN_DIR].map(folder => [folder, path.join(source, folder)]));
  await copyTrees(trees, runtime, ["package.json"], actions);
  await copyFile(path.join(source, "package.json"), path.join(runtime, "package.json"));
  await copyDependencies(source, path.join(runtime, "node_modules"));
  actions.push(`refreshed runtime -> ${runtime}`);
}
/**
 * The local marketplace Claude Code and Codex install from: the committed plugin package, with its MCP entry pinned
 * to the installed runtime instead of `npx`, so sessions start without the network.
 */
async function writeLocalMarketplace(source: string, market: string, cli: string, actions: string[]) {
  const pkg = JSON.parse(await readFile(path.join(source, "package.json"), "utf8"));
  const claudeManifest = path.join(".claude-plugin", "marketplace.json");
  const codexManifest = path.join(".agents", "plugins", "marketplace.json");
  await copyTrees({ [PLUGIN_DIR]: path.join(source, PLUGIN_DIR) }, market, [claudeManifest, codexManifest], actions);
  for (const file of [".mcp.json", "mcp.json"])
    await writeJson(path.join(market, PLUGIN_DIR, file), mcpServers(mcpConfig(cli)));
  await writeJson(path.join(market, claudeManifest), claudeMarketplace(MARKET_NAME, pkg.version, pkg.description));
  await writeJson(path.join(market, codexManifest), codexMarketplace(MARKET_NAME));
  actions.push(`wrote local marketplace -> ${market}`);
}
/** Cursor app: the local plugin supplies session-start context; MCP and skills stay in the home folder. */
async function writeCursorPlugin(source: string, plugin: string, actions: string[]) {
  const bundle = path.join(source, PLUGIN_DIR);
  const manifestFile = path.join(".cursor-plugin", "plugin.json");
  await copyTrees({ rules: path.join(bundle, "rules"), hooks: path.join(bundle, "hooks") }, plugin, [manifestFile], actions);
  const manifest = JSON.parse(await readFile(path.join(bundle, manifestFile), "utf8"));
  delete manifest.skills;
  delete manifest.mcpServers;
  await writeJson(path.join(plugin, manifestFile), manifest);
}
function runHostCli(env: string, fallback: string, args: string[]) {
  const command = process.env[env] || fallback;
  const result = spawnSync(command, args, { encoding: "utf8" });
  if (result.error || result.status !== 0) {
    return `${fallback} CLI unavailable or failed; run manually: ${[fallback, ...args].join(" ")}`;
  }
  return undefined;
}
const runClaude = (args: string[]) => runHostCli("UNCAMP_CLAUDE_CLI", "claude", args);
const runCodex = (args: string[]) => runHostCli("UNCAMP_CODEX_CLI", "codex", args);
const HOST_STEPS = {
  claude: {
    add: (market: string) => [
      ["plugin", "marketplace", "add", market, "--scope", "user"],
      ["plugin", "install", PLUGIN_ID, "--scope", "user"],
    ],
    remove: [
      ["plugin", "uninstall", PLUGIN_ID, "--scope", "user"],
      ["plugin", "marketplace", "remove", MARKET_NAME, "--scope", "user"],
    ],
    run: runClaude,
  },
  codex: {
    add: (market: string) => [
      ["plugin", "marketplace", "add", market],
      ["plugin", "add", PLUGIN_ID],
    ],
    remove: [
      ["plugin", "remove", PLUGIN_ID],
      ["plugin", "marketplace", "remove", MARKET_NAME],
    ],
    run: runCodex,
  },
};
function pluginSteps(host: "claude" | "codex", market: string | undefined, actions: string[], quiet = false) {
  const steps = HOST_STEPS[host];
  for (const args of market ? steps.add(market) : steps.remove) {
    const failure = steps.run(args);
    if (failure && !quiet) actions.push(failure);
  }
}
/** Codex: drop the `[mcp_servers.uncamp]` table and plugin entries older uncamp versions wrote by hand. */
async function cleanCodexConfig(base: string, cli: string, ownsMcp: boolean, actions: string[]) {
  const file = path.join(base, ".codex/config.toml");
  if (!(await exists(file))) return;
  let text = await readFile(file, "utf8");
  const old = tomlSection(text, "mcp_servers.uncamp");
  if (old) {
    const ours = ownsMcp || old.includes("trace_runtime.mcp_server") || old.includes(JSON.stringify(cli));
    if (!ours) throw new Error("uncamp MCP server is already in use by another configuration");
    text = removeTomlSection(text, "mcp_servers.uncamp");
  }
  text = removeTomlSection(text, `marketplaces.${MARKET_NAME}`);
  text = removeTomlSection(text, `plugins."${PLUGIN_ID}"`);
  if (text.trim() !== (await readFile(file, "utf8")).trim()) await configEdit(file, text, actions);
}

export async function runInstall(requested?: string[], dry = false, source = root()) {
  const base = home();
  const selectedHosts = validateHosts(requested ?? hosts.filter((host) => existsSync(path.join(base, `.${host}`))));
  const stateRoot = process.env.UNCAMP_HOME || path.join(base, ".uncamp");
  const optOutFile = path.join(stateRoot, "host-opt-outs.json");
  const optOuts = new Set<string>();
  try {
    const data = JSON.parse(await readFile(optOutFile, "utf8"));
    for (const host of Array.isArray(data.hosts) ? data.hosts : [])
      if (typeof host === "string" && host.trim()) optOuts.add(host.trim().toLowerCase());
  } catch {}
  for (const host of (process.env.UNCAMP_DISABLED_HOSTS ?? "").split(","))
    if (host.trim()) optOuts.add(host.trim().toLowerCase());
  const selected = selectedHosts.filter((host) => !optOuts.has(host));
  const nightly = await isNightly(source);
  const runtime = path.join(base, runtimeDir(nightly));
  const cli = path.join(runtime, "dist/cli.js");
  const market = path.join(base, marketplace(nightly));
  const actions: string[] = selectedHosts
    .filter((host) => optOuts.has(host))
    .map((host) => `skipped ${host}: ~/.uncamp/host-opt-outs.json disables this host`);
  const created = new Set<string>();
  if (!selected.length) return actions;
  if (dry) {
    actions.push(`would refresh runtime -> ${runtime}`);
    if (selected.some((host) => host !== "cursor")) actions.push(`would write local marketplace -> ${market}`);
    for (const host of selected) {
      actions.push(`would install ${host}`);
      if (host === "claude") actions.push(`would run claude plugin marketplace add ${market} and install ${PLUGIN_ID}`);
      if (host === "codex") actions.push(`would run codex plugin marketplace add ${market} and add ${PLUGIN_ID}`);
      if (host === "cursor") {
        actions.push(`would add uncamp to ${path.join(base, ".cursor/mcp.json")}`);
        actions.push(`would copy the Cursor plugin (session-start context) -> ${path.join(base, CURSOR_PLUGIN)}`);
        for (const skill of SKILLS)
          actions.push(`would copy cursor skill ${skill} -> ${path.join(base, CURSOR_SKILLS, skill)}`);
      }
      actions.push(`would configure rule -> ${path.join(base, RULE_FILES[host])}`);
    }
    return actions;
  }
  const previous = await readManifest(base, nightly);
  const other = await readManifest(base, !nightly);
  const switching = selected.filter(host => other.hosts?.includes(host));
  if (switching.length && process.env.UNCAMP_AUTO_UPDATE_IN_PROGRESS === "1")
    throw new Error("host channel changed during update; retry from a fresh session");
  const previousHosts = new Set<string>(Array.isArray(previous.hosts) ? previous.hosts : []);
  const previouslyCreated = new Set<string>(Array.isArray(previous.created) ? previous.created : []);
  const mcpHosts = new Set<string>(Array.isArray(previous.mcp_hosts) ? previous.mcp_hosts : []);
  if (switching.includes("cursor")) {
    for (const skill of SKILLS) {
      const relative = path.join(CURSOR_SKILLS, skill);
      if (other.created?.includes(relative)) previouslyCreated.add(relative);
    }
  }
  // Codex: remove the legacy direct uncamp MCP entry only when it is ours.
  if (selected.includes("codex")) {
    const text = await readFile(path.join(base, ".codex/config.toml"), "utf8").catch(() => "");
    const old = tomlSection(text, "mcp_servers.uncamp");
    if (
      old &&
      !mcpHosts.has("codex") &&
      !old.includes("trace_runtime.mcp_server") &&
      !old.includes(JSON.stringify(cli))
    )
      throw new Error("uncamp MCP server is already in use by another configuration");
  }
  if (source !== runtime) await installRuntime(source, runtime, actions);
  if (selected.some((host) => host !== "cursor")) {
    await writeLocalMarketplace(source, market, cli, actions);
    created.add(marketplace(nightly));
  }
  for (const host of selected) {
    const legacyRoot = LEGACY_SKILL_ROOTS[host];
    if (legacyRoot)
      for (const skill of SKILLS) {
        const rel = path.join(legacyRoot, skill);
        if (!previouslyCreated.has(rel)) continue;
        const copy = path.join(base, rel);
        if (await exists(copy))
          actions.push(`left in place (the plugin now provides these skills; move to Trash yourself or ask your agent): ${copy}`);
      }
    if (host === "codex") {
      await cleanCodexConfig(base, cli, mcpHosts.has(host), actions);
      mcpHosts.delete(host);
      if (previousHosts.has(host) || switching.includes(host)) pluginSteps("codex", undefined, actions, true);
      pluginSteps("codex", market, actions);
      actions.push(`installed Codex plugin ${PLUGIN_ID} from ${market}`);
    } else if (host === "claude") {
      const legacyFile = path.join(base, ".claude.json");
      const legacy = await readJson(legacyFile);
      if (isLegacyMcp(legacy.mcpServers?.uncamp)) {
        delete legacy.mcpServers.uncamp;
        if (!Object.keys(legacy.mcpServers).length) delete legacy.mcpServers;
        const backup = await backupBeforeEdit(legacyFile);
        await writeJson(legacyFile, legacy);
        actions.push(`edited ${legacyFile}${backup ? `; backup: ${backup}` : ""}`);
      }
      if (previousHosts.has(host) || switching.includes(host)) pluginSteps("claude", undefined, actions, true);
      pluginSteps("claude", market, actions);
      actions.push(`installed Claude Code plugin ${PLUGIN_ID} from ${market}`);
    } else {
      const file = path.join(base, ".cursor/mcp.json");
      const data = await readJson(file);
      const before = JSON.stringify(data);
      data.mcpServers ??= {};
      const previous = data.mcpServers.uncamp;
      const old = data.mcpServers[MCP_SERVER_NAME];
      const expected = mcpConfig(cli);
      const matches = old?.command === expected.command && JSON.stringify(old.args) === JSON.stringify(expected.args);
      const priorCli = path.join(base, runtimeDir(!nightly), "dist/cli.js");
      const channelSwitch = switching.includes(host) && other.mcp_hosts?.includes(host)
        && JSON.stringify(old?.args) === JSON.stringify([priorCli, "mcp"]);
      if (old && !matches && !channelSwitch && !isLegacyMcp(old) && !(old.args ?? []).includes(cli)) {
        throw new Error(`${MCP_SERVER_NAME} MCP server is already in use by another configuration`);
      }
      const previousMatches = previous?.command === expected.command && JSON.stringify(previous.args) === JSON.stringify(expected.args);
      const previousOwned = (mcpHosts.has(host) && previousMatches) || isLegacyMcp(previous);
      if (previousOwned) delete data.mcpServers.uncamp;
      data.mcpServers[MCP_SERVER_NAME] = expected;
      if (JSON.stringify(data) !== before) {
        const backup = await backupBeforeEdit(file);
        await writeJson(file, data);
        actions.push(`edited ${file}${backup ? `; backup: ${backup}` : ""}`);
      }
      if (!matches || mcpHosts.has(host) || isLegacyMcp(old) || previousOwned) mcpHosts.add(host);
      const plugin = path.join(base, CURSOR_PLUGIN);
      await writeCursorPlugin(source, plugin, actions);
      created.add(CURSOR_PLUGIN);
      actions.push(`copied Cursor plugin -> ${plugin}`);
      await copySkills(source, path.join(base, CURSOR_SKILLS), created, previouslyCreated, actions, host);
    }
    await applyRule(path.join(base, RULE_FILES[host]), actions, false, source);
    actions.push(`installed ${host}`);
  }
  created.add(runtimeDir(nightly));
  const manifest = {
    hosts: [...new Set([...previousHosts, ...selected])].sort(),
    mcp_hosts: [...mcpHosts],
    created: [...new Set([...previouslyCreated, ...created])],
    installed_at: new Date().toISOString(),
  };
  const manifestPath = await writeManifest(base, manifest, nightly);
  if (switching.length) {
    const moved = new Set<string>(switching);
    const remaining = (list: string[] = []) => list.filter(host => !moved.has(host));
    await writeManifest(base, {
      ...other, hosts: remaining(other.hosts), mcp_hosts: remaining(other.mcp_hosts),
      created: (other.created ?? []).filter((rel: string) => !created.has(rel)),
    }, !nightly);
  }
  actions.push(`wrote install manifest -> ${manifestPath}`);
  return actions;
}

export async function runUninstall(requested?: string[], dry = false) {
  const base = home();
  const nightly = await isNightly(root());
  const manifest: any = await readManifest(base, nightly);
  const manifestFile = path.join(base, ".uncamp", nightly ? "nightly" : "", "install-manifest.json");
  const installed: string[] = manifest.hosts ?? [];
  const selected = validateHosts(requested ?? installed);
  const other = await readManifest(base, !nightly);
  if (selected.some(host => other.hosts?.includes(host)))
    throw new Error("selected host belongs to the other channel; use its uninstall command");
  const mcpHosts = new Set<string>(Array.isArray(manifest.mcp_hosts) ? manifest.mcp_hosts : []);
  const remainingHosts = installed.filter(host => !selected.some(removed => removed === host));
  const actions: string[] = [];
  const created: string[] = manifest.created ?? [];
  if (!selected.length && !created.length) return actions;

  const skillRoots = selected.map(host => host === "cursor" ? CURSOR_SKILLS : LEGACY_SKILL_ROOTS[host]);
  const released = new Set(skillRoots.flatMap(dir => SKILLS.map(skill => path.join(dir, skill))));
  if (selected.includes("cursor")) released.add(CURSOR_PLUGIN);
  if (!remainingHosts.some(host => host !== "cursor")) released.add(marketplace(nightly));

  const left = new Set<string>();
  for (const host of selected) {
    const ruleFile = path.join(base, RULE_FILES[host]);
    if (dry) {
      actions.push(`would uninstall ${host}`);
      if (host !== "cursor") actions.push(`would remove the ${host} plugin ${PLUGIN_ID}`);
      actions.push(`would remove ${host} rule block`);
      if (host === "cursor" && await exists(ruleFile)) {
        const content = await readFile(ruleFile, "utf8");
        if (onlyFrontmatter(content.replace(RULE_RE, ""))) left.add(ruleFile);
      }
    } else {
      if (host === "codex") {
        pluginSteps("codex", undefined, actions);
        const file = path.join(base, ".codex/config.toml");
        if (await exists(file)) {
          let text = await readFile(file, "utf8");
          if (mcpHosts.has(host)) text = removeTomlSection(text, "mcp_servers.uncamp");
          text = removeTomlSection(text, `marketplaces.${MARKET_NAME}`);
          text = removeTomlSection(text, `plugins."${PLUGIN_ID}"`);
          if (text.trim() !== (await readFile(file, "utf8")).trim()) await configEdit(file, text, actions);
        }
      } else if (host === "cursor") {
        const file = path.join(base, ".cursor/mcp.json");
        if (await exists(file)) {
          const data = await readJson(file);
          const before = JSON.stringify(data);
          if (mcpHosts.has(host) && data.mcpServers) delete data.mcpServers[MCP_SERVER_NAME];
          if (JSON.stringify(data) !== before) {
            const backup = await backupBeforeEdit(file);
            await writeJson(file, data);
            actions.push(`edited ${file}${backup ? `; backup: ${backup}` : ""}`);
          }
        }
      } else {
        pluginSteps("claude", undefined, actions);
      }
      await applyRule(ruleFile, actions, true);
      if (host === "cursor" && await exists(ruleFile) && onlyFrontmatter(await readFile(ruleFile, "utf8")))
        left.add(ruleFile);
      actions.push(`uninstalled ${host}`);
    }
    if (host !== "cursor") {
      left.add(path.join(base, `.${host}/plugins/cache`, MARKET_NAME));
    }
    mcpHosts.delete(host);
  }
  const remaining = created.filter(rel => {
    if (remainingHosts.length && !released.has(rel)) return true;
    left.add(path.join(base, rel));
    return false;
  });
  for (const file of left) await reportLeftInPlace(file, actions, dry);

  if (!remainingHosts.length) {
    const hadManifest = await exists(manifestFile);
    if (!dry && hadManifest)
      await writeManifest(base, { ...manifest, hosts: [], created: [], mcp_hosts: [] }, nightly);
    if (installed.length || created.length)
      await reportLeftInPlace(manifestFile, actions, dry, dry ? " (would be emptied)" : " (now empty)");
    for (const dir of [path.join(base, ".uncamp-plugins"), path.join(base, ".uncamp")]) {
      const entries = await readdir(dir).catch(() => undefined);
      if (entries?.length === 0) await reportLeftInPlace(dir, actions, dry);
    }
  } else if (!dry && selected.length) {
    const file = await writeManifest(base, { ...manifest, hosts: remainingHosts, created: remaining, mcp_hosts: [...mcpHosts] }, nightly);
    actions.push(`updated install manifest -> ${file}`);
  }
  return actions;
}
export async function configureProject(project: string, agents: string[]) {
  const root = await projectRoot(project);
  if (!hosts.includes(agents[0] ?? "")) throw new Error("unknown host");
  if (existsSync(path.join(root, ".uncamp", "opt-out")))
    throw new Error(`uncamp is opted out for this project: ${root}`);
  const prefs = await import("./preferences.js");
  const old = await prefs.loadPreferences(root);
  const merged = [...new Set([...(old.agents ?? []), ...agents])].sort();
  // Project records stay local by default. Published notes are added to Git by exact path.
  let ignoreNotice = "";
  let top: string | undefined;
  try { top = execFileSync("git", ["-C", root, "rev-parse", "--show-toplevel"], { encoding: "utf8", stdio: ["ignore", "pipe", "ignore"] }).trim(); }
  catch { /* A project need not be a Git repository. */ }
  if (top && path.resolve(top) === root) {
      const ignoreFile = path.join(root, ".gitignore");
      try { if ((await lstat(ignoreFile)).isSymbolicLink()) throw new SchemaError(`symlinked project .gitignore: ${ignoreFile}`); }
      catch (e: any) { if (e.code !== "ENOENT") throw e; }
      const previous = await readFile(ignoreFile, "utf8").catch((e: any) => { if (e.code === "ENOENT") return ""; throw e; });
      if (!previous.split(/\r?\n/).some(line => line.trim() === ".uncamp/")) {
        await atomicWriteText(ignoreFile, `${previous}${previous && !previous.endsWith("\n") ? "\n" : ""}.uncamp/\n`);
        ignoreNotice = "ignored .uncamp/ in project .gitignore";
      }
      const tracked = execFileSync("git", ["-C", root, "ls-files", ".uncamp"], { encoding: "utf8" }).trim();
      if (tracked) ignoreNotice += `${ignoreNotice ? "; " : ""}already tracked .uncamp files remain tracked; review them before publishing`;
  }
  await writePreferences(root, { configured: true, agents: merged });
  const rulePath = agents.includes("cursor")
    ? ".cursor/rules/uncamp.mdc"
    : agents.includes("claude")
      ? "CLAUDE.local.md"
      : "AGENTS.local.md";
  const rule = path.join(root, rulePath);
  await editRule(rule);
  return [`configured ${agents.join(", ")}`, ...(ignoreNotice ? [ignoreNotice] : [])];
}
export async function unconfigureProject(project: string) {
  const root = uncampProjectRoot(project);
  await writePreferences(root, { configured: false, agents: [] });
  const actions = ["removed uncamp project wiring"];
  for (const rel of ["AGENTS.local.md", "CLAUDE.local.md", ".cursor/rules/uncamp.mdc"]) {
    const file = path.join(root, rel);
    const result = await editRule(file, true);
    if (result.changed && onlyFrontmatter(await readFile(file, "utf8")))
      actions.push(`left in place (empty rule file; move to Trash yourself or ask your agent): ${file}`);
  }
  return actions;
}

export async function runRollback(requested?: string[], dry = false) {
  const base = home();
  const installed = (await readManifest(base, true)).hosts ?? [];
  const selected = validateHosts(requested ?? installed);
  if (!selected.length || selected.some(host => !installed.includes(host)))
    throw new Error("select a host managed by nightly");
  let source = path.join(base, runtimeDir(false));
  if (!(await exists(path.join(source, "package.json")))) {
    if (dry) return [`would fetch uncamp@latest and switch ${selected.join(",")} to stable`];
    const prefix = path.join(base, ".uncamp/nightly/stable-package");
    await mkdir(prefix, { recursive: true });
    const result = spawnSync("npm", ["install", "--prefix", prefix, "--ignore-scripts", "--no-audit", "--no-fund", "uncamp@latest"], {
      cwd: base, encoding: "utf8", timeout: 120_000,
    });
    if (result.status !== 0) throw new Error("could not fetch stable uncamp; nightly remains installed");
    source = path.join(prefix, "node_modules/uncamp");
  }
  const pkg = JSON.parse(await readFile(path.join(source, "package.json"), "utf8"));
  if (pkg.name !== "uncamp" || !/^\d+\.\d+\.\d+$/.test(pkg.version)) throw new Error("invalid stable package");
  return runInstall(selected, dry, source);
}

/** Allowlist fields and values. Never include paths, project records, config text or errors. */
export async function channelReport() {
  async function report(nightly: boolean) {
    const base = home();
    const managed = await readManifest(base, nightly);
    const dir = path.join(base, runtimeDir(nightly));
    const pkg = await readJson(path.join(dir, "package.json")).catch(() => ({}));
    const update = await readJson(path.join(dir, "..", "update-install.json")).catch(() => ({}));
    return {
      hosts: hosts.filter(host => Array.isArray(managed.hosts) && managed.hosts.includes(host)).sort(),
      version: typeof pkg.version === "string" && /^\d+\.\d+\.\d+(?:-nightly(?:\.\d+)+)?$/.test(pkg.version) ? pkg.version : null,
      last_update: ["running", "installed", "failed"].includes(update.status) ? update.status : null,
    };
  }
  return { node: process.versions.node, stable: await report(false), nightly: await report(true) };
}
