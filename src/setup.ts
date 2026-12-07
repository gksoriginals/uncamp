import { cp, mkdir, readFile, readdir, writeFile, copyFile, access } from "node:fs/promises";
import { existsSync } from "node:fs";
import path from "node:path";
import os from "node:os";
import { spawnSync } from "node:child_process";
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
import { moveOwnedPathToTrash } from "./trash.js";
import { backupBeforeEdit } from "./install/config.js";
import { readManifest, writeManifest } from "./install/manifest.js";
import { validateHosts } from "./install/hosts.js";

// How each host gets uncamp (verified host by host; see docs/engineering.md, "Install surfaces"):
// - Claude Code: the uncamp plugin (skills + MCP + lifecycle prompt hooks) from a local marketplace, plus the
//   always-on rule in ~/.claude/CLAUDE.md, because a plugin cannot add always-loaded instructions.
// - Codex: the uncamp plugin (skills + MCP + lifecycle prompt hooks) from the same local marketplace, plus the
//   rule in ~/.codex/AGENTS.md. Hook execution is subject to Codex's plugin trust review.
// - Cursor: the local plugin supplies the rule and lifecycle prompt hooks; MCP (~/.cursor/mcp.json), skills
//   (~/.cursor/skills) and the rule copy (~/.cursor/rules/uncamp.mdc) remain in the home folder for the CLI.
const hosts = ["codex", "claude", "cursor"];
const MARKET = ".uncamp-plugins/marketplace";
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
async function trash(file: string) {
  if (!(await exists(file))) return undefined;
  return moveOwnedPathToTrash(file);
}
async function trashIfEmpty(dir: string) {
  try {
    if ((await readdir(dir)).length) return undefined;
  } catch {
    return undefined;
  }
  return trash(dir);
}

/** True when a rule file holds nothing but optional frontmatter. */
function onlyFrontmatter(text: string): boolean {
  return !text.replace(/^---\n[\s\S]*?\n---\n?/, "").trim();
}

async function editRule(file: string, remove = false) {
  let old = "";
  try {
    old = await readFile(file, "utf8");
  } catch {}
  const block = ruleBlock(await canonicalRule(root()));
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
async function applyRule(file: string, actions: string[], remove = false) {
  const result = await editRule(file, remove);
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
    await cp(own, destination, { recursive: true });
    return;
  }
  const parent = path.dirname(source);
  if (path.basename(parent) !== "node_modules") throw new Error(`uncamp dependencies not found near ${source}`);
  const self = path.basename(source);
  await cp(parent, destination, {
    recursive: true,
    filter: (item) => {
      const first = path.relative(parent, item).split(path.sep)[0];
      return first !== self && first !== ".bin" && first !== ".package-lock.json";
    },
  });
}
async function installRuntime(source: string, runtime: string, actions: string[]) {
  if (await exists(runtime)) {
    const moved = await trash(runtime);
    actions.push(`moved previous runtime to Trash: ${runtime} -> ${moved}`);
  }
  await mkdir(path.dirname(runtime), { recursive: true });
  for (const folder of ["dist", "rules", PLUGIN_DIR]) {
    await cp(path.join(source, folder), path.join(runtime, folder), { recursive: true });
  }
  await copyFile(path.join(source, "package.json"), path.join(runtime, "package.json"));
  await copyDependencies(source, path.join(runtime, "node_modules"));
  actions.push(`refreshed runtime -> ${runtime}`);
}
/**
 * The local marketplace Claude Code and Codex install from: the committed plugin package, with its MCP entry pinned
 * to the installed runtime instead of `npx`, so sessions start without the network.
 */
async function writeLocalMarketplace(runtime: string, market: string, cli: string, actions: string[]) {
  if (await exists(market)) await trash(market);
  const pkg = JSON.parse(await readFile(path.join(runtime, "package.json"), "utf8"));
  await mkdir(market, { recursive: true });
  await cp(path.join(runtime, PLUGIN_DIR), path.join(market, PLUGIN_DIR), { recursive: true });
  for (const file of [".mcp.json", "mcp.json"])
    await writeJson(path.join(market, PLUGIN_DIR, file), mcpServers(mcpConfig(cli)));
  await writeJson(
    path.join(market, ".claude-plugin/marketplace.json"),
    claudeMarketplace(MARKET_NAME, pkg.version, pkg.description),
  );
  await writeJson(path.join(market, ".agents/plugins/marketplace.json"), codexMarketplace(MARKET_NAME));
  actions.push(`wrote local marketplace -> ${market}`);
}
/** Cursor app: the local plugin supplies the rule and lifecycle hooks; MCP and skills stay in the home folder. */
async function writeCursorPlugin(runtime: string, plugin: string) {
  if (await exists(plugin)) await trash(plugin);
  const source = path.join(runtime, PLUGIN_DIR);
  await mkdir(plugin, { recursive: true });
  await cp(path.join(source, "rules"), path.join(plugin, "rules"), { recursive: true });
  await cp(path.join(source, "hooks"), path.join(plugin, "hooks"), { recursive: true });
  const manifest = JSON.parse(await readFile(path.join(source, ".cursor-plugin/plugin.json"), "utf8"));
  delete manifest.skills;
  delete manifest.mcpServers;
  await writeJson(path.join(plugin, ".cursor-plugin/plugin.json"), manifest);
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

export async function runInstall(requested?: string[], dry = false) {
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
  const source = root();
  const runtime = path.join(base, ".uncamp/runtime");
  const cli = path.join(runtime, "dist/cli.js");
  const market = path.join(base, MARKET);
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
        actions.push(`would copy the Cursor plugin (rule and lifecycle hooks) -> ${path.join(base, CURSOR_PLUGIN)}`);
        for (const skill of SKILLS)
          actions.push(`would copy cursor skill ${skill} -> ${path.join(base, CURSOR_SKILLS, skill)}`);
      }
      actions.push(`would configure rule -> ${path.join(base, RULE_FILES[host])}`);
    }
    return actions;
  }
  const previous = await readManifest(base);
  const previousHosts = new Set<string>(Array.isArray(previous.hosts) ? previous.hosts : []);
  const previouslyCreated = new Set<string>(Array.isArray(previous.created) ? previous.created : []);
  const mcpHosts = new Set<string>(Array.isArray(previous.mcp_hosts) ? previous.mcp_hosts : []);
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
  await installRuntime(source, runtime, actions);
  if (selected.some((host) => host !== "cursor")) {
    await writeLocalMarketplace(runtime, market, cli, actions);
    created.add(MARKET);
  }
  for (const host of selected) {
    const legacyRoot = LEGACY_SKILL_ROOTS[host];
    if (legacyRoot)
      for (const skill of SKILLS) {
        const rel = path.join(legacyRoot, skill);
        if (!previouslyCreated.has(rel)) continue;
        const moved = await trash(path.join(base, rel));
        previouslyCreated.delete(rel);
        if (moved) actions.push(`moved skill copy the plugin now provides to Trash: ${path.join(base, rel)}`);
      }
    if (host === "codex") {
      await cleanCodexConfig(base, cli, mcpHosts.has(host), actions);
      mcpHosts.delete(host);
      if (previousHosts.has(host)) pluginSteps("codex", undefined, actions, true);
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
      if (previousHosts.has(host)) pluginSteps("claude", undefined, actions, true);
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
      if (old && !matches && !isLegacyMcp(old) && !(old.args ?? []).includes(cli)) {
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
      await writeCursorPlugin(runtime, plugin);
      created.add(CURSOR_PLUGIN);
      actions.push(`copied Cursor plugin -> ${plugin}`);
      await copySkills(source, path.join(base, CURSOR_SKILLS), created, previouslyCreated, actions, host);
    }
    await applyRule(path.join(base, RULE_FILES[host]), actions);
    actions.push(`installed ${host}`);
  }
  created.add(".uncamp/runtime");
  const manifest = {
    hosts: [...new Set([...previousHosts, ...selected])].sort(),
    mcp_hosts: [...mcpHosts],
    created: [...new Set([...previouslyCreated, ...created])],
    installed_at: new Date().toISOString(),
  };
  const manifestPath = await writeManifest(base, manifest);
  actions.push(`wrote install manifest -> ${manifestPath}`);
  return actions;
}

export async function runUninstall(requested?: string[], dry = false) {
  const base = home();
  const manifest: any = await readManifest(base);
  const selected = validateHosts(requested ?? manifest.hosts ?? []);
  const mcpHosts = new Set<string>(Array.isArray(manifest.mcp_hosts) ? manifest.mcp_hosts : []);
  const remainingHosts: string[] = (manifest.hosts ?? []).filter(
    (host: string) => !selected.includes(host as (typeof selected)[number]),
  );
  const actions: string[] = [];
  if (dry) {
    for (const host of selected) {
      actions.push(`would uninstall ${host}`);
      if (host !== "cursor") actions.push(`would remove the ${host} plugin ${PLUGIN_ID}`);
      actions.push(`would remove ${host} rule block`);
    }
    for (const rel of manifest.created ?? []) actions.push(`would move ${path.join(base, rel)} to Trash`);
    return actions;
  }
  for (const host of selected) {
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
      const cache = path.join(base, ".codex/plugins/cache", MARKET_NAME);
      const moved = await trash(cache);
      if (moved) actions.push(`moved Codex plugin cache to Trash: ${cache} -> ${moved}`);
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
      const cache = path.join(base, ".claude/plugins/cache", MARKET_NAME);
      const moved = await trash(cache);
      if (moved) actions.push(`moved Claude Code plugin cache to Trash: ${cache} -> ${moved}`);
    }
    const ruleFile = path.join(base, RULE_FILES[host]);
    await applyRule(ruleFile, actions, true);
    if (ruleFile.endsWith(".mdc") && (await exists(ruleFile)) && onlyFrontmatter(await readFile(ruleFile, "utf8"))) {
      const moved = await trash(ruleFile);
      if (moved) actions.push(`moved empty Cursor rule to Trash: ${ruleFile} -> ${moved}`);
    }
    actions.push(`uninstalled ${host}`);
  }
  const skillRoots = selected.map((host) => (host === "cursor" ? CURSOR_SKILLS : LEGACY_SKILL_ROOTS[host]));
  const skillPaths = new Set<string>(
    skillRoots.flatMap((rootDir) => SKILLS.map((skill) => path.join(base, rootDir, skill))),
  );
  const owned = new Set<string>((manifest.created ?? []).map((rel: string) => path.resolve(base, rel)));
  const marketInUse = remainingHosts.some((host) => host !== "cursor");
  const targets = [...owned].filter(
    (target) =>
      (target === path.join(base, ".uncamp/runtime") && !remainingHosts.length) ||
      (target === path.join(base, MARKET) && !marketInUse) ||
      (target === path.join(base, CURSOR_PLUGIN) && selected.includes("cursor")) ||
      skillPaths.has(target),
  );
  for (const target of targets) {
    const moved = await trash(target);
    if (moved) actions.push(`moved uncamp-created path to Trash: ${target} -> ${moved}`);
  }
  const remaining = (manifest.created ?? []).filter((rel: string) => !targets.includes(path.resolve(base, rel)));
  if (!remainingHosts.length && !remaining.length) {
    const manifestFile = path.join(base, ".uncamp/install-manifest.json");
    const moved = await trash(manifestFile);
    if (moved) actions.push(`moved install manifest to Trash: ${manifestFile} -> ${moved}`);
    for (const dir of [path.join(base, ".uncamp-plugins"), path.join(base, ".uncamp")]) {
      const gone = await trashIfEmpty(dir);
      if (gone) actions.push(`moved empty folder to Trash: ${dir}`);
    }
  } else {
    const file = await writeManifest(base, { ...manifest, hosts: remainingHosts, created: remaining });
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
  await writePreferences(root, { configured: true, agents: merged });
  const rulePath = agents.includes("cursor")
    ? ".cursor/rules/uncamp.mdc"
    : agents.includes("claude")
      ? "CLAUDE.local.md"
      : "AGENTS.local.md";
  const rule = path.join(root, rulePath);
  await editRule(rule);
  return [`configured ${agents.join(", ")}`];
}
export async function unconfigureProject(project: string) {
  const root = uncampProjectRoot(project);
  await writePreferences(root, { configured: false, agents: [] });
  for (const rel of ["AGENTS.local.md", "CLAUDE.local.md", ".cursor/rules/uncamp.mdc"]) {
    const file = path.join(root, rel);
    const result = await editRule(file, true);
    if (result.changed && onlyFrontmatter(await readFile(file, "utf8"))) await trash(file);
  }
  return ["removed uncamp project wiring"];
}
