import { cp, mkdir, readFile, writeFile, copyFile, access } from "node:fs/promises";
import { existsSync } from "node:fs";
import path from "node:path";
import os from "node:os";
import { fileURLToPath } from "node:url";
import { spawnSync } from "node:child_process";
import { writePreferences } from "./preferences.js";
import { syncPlugins } from "./scripts/sync.js";
import { defaultIndexPath, removeProject } from "./projectRoot.js";
import { moveOwnedPathToTrash } from "./trash.js";
import { backupBeforeEdit } from "./install/config.js";
import { readManifest, writeManifest } from "./install/manifest.js";
import { validateHosts } from "./install/hosts.js";

const hosts = ["codex", "claude", "cursor"];
const skills = ["uncamp", "uncamp-session-end", "uncamp-memory-writer", "uncamp-hygienic-setup"];
const home = () => process.env.HOME || os.homedir();
const root = () => path.resolve(path.dirname(fileURLToPath(import.meta.url)), "..");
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
function ruleBlock(canonical: string) {
  return `<!-- uncamp-rule:start v=2.0 -->\n${canonical.trim()}\n<!-- uncamp-rule:end -->`;
}
const RULE_RE = /<!-- uncamp-rule:start(?: v=[^>]*)? -->[\s\S]*?<!-- uncamp-rule:end -->/;
/** Cursor applies a `.mdc` rule on every request only with `alwaysApply: true` frontmatter (from the template). */
async function cursorFrontmatter(): Promise<string> {
  const template = await readFile(path.join(root(), "plugins/uncamp/hosts/rules-src/project-cursor.mdc"), "utf8");
  const match = template.match(/^---\n[\s\S]*?\n---\n/);
  return match ? match[0] : "---\nalwaysApply: true\n---\n";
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
  const canonical = await readFile(path.join(root(), "agent-rules/project-rule.md"), "utf8");
  const block = ruleBlock(canonical);
  let next = remove
    ? old.replace(new RegExp(RULE_RE.source + "\\n?", "g"), "").trimEnd() + "\n"
    : RULE_RE.test(old)
      ? old.replace(RULE_RE, block)
      : `${old.trimEnd()}${old.trim() ? "\n\n" : ""}${block}\n`;
  if (!remove && file.endsWith(".mdc") && !old.trim()) next = `${await cursorFrontmatter()}\n${block}\n`;
  if (!old && remove) next = old;
  if (next !== old) {
    const backup = await backupBeforeEdit(file);
    await mkdir(path.dirname(file), { recursive: true });
    await writeFile(file, next);
    return { changed: true, backup };
  }
  return { changed: false, backup: undefined };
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
function skillRoot(base: string, host: string) {
  return path.join(base, host === "codex" ? ".agents/skills" : host === "claude" ? ".claude/skills" : ".cursor/skills");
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
  for (const skill of skills) {
    const destination = path.join(destinationRoot, skill);
    const existed = await exists(destination);
    const relative = path.relative(home(), destination);
    if (existed && !previouslyCreated.has(relative)) {
      actions.push(`left pre-existing skill unchanged: ${destination}`);
      continue;
    }
    await cp(path.join(source, "skills", skill), destination, { recursive: true, force: true });
    if (!existed) created.add(relative);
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
  for (const folder of ["dist", "skills", "agent-rules", "plugins"]) {
    await cp(path.join(source, folder), path.join(runtime, folder), { recursive: true });
  }
  await copyFile(path.join(source, "package.json"), path.join(runtime, "package.json"));
  await copyDependencies(source, path.join(runtime, "node_modules"));
  await syncPlugins(path.join(runtime, "plugins-build"));
  actions.push(`refreshed runtime -> ${runtime}`);
}
async function runClaude(args: string[]) {
  const command = process.env.UNCAMP_CLAUDE_CLI || "claude";
  const result = spawnSync(command, args, { encoding: "utf8" });
  if (result.error || result.status !== 0) {
    return `Claude CLI unavailable or failed; run manually: ${[command, ...args].join(" ")}`;
  }
  return undefined;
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
  const manifestFile = path.join(base, ".uncamp/install-manifest.json");
  const actions: string[] = selectedHosts
    .filter((host) => optOuts.has(host))
    .map((host) => `skipped ${host}: ~/.uncamp/host-opt-outs.json disables this host`);
  const created = new Set<string>();
  if (!selected.length) return actions;
  if (dry) {
    actions.push(`would refresh runtime -> ${runtime}`);
    for (const host of selected) {
      actions.push(`would install ${host}`);
      for (const skill of skills) {
        actions.push(`would copy ${host} skill ${skill} -> ${path.join(skillRoot(base, host), skill)}`);
      }
      const rules =
        host === "codex"
          ? [".codex/AGENTS.md"]
          : host === "cursor"
            ? [".cursor/rules/uncamp.mdc"]
            : [".claude/CLAUDE.md"];
      for (const rel of rules) actions.push(`would configure rule -> ${path.join(base, rel)}`);
      if (host === "claude") {
        const marketplace = path.join(base, ".uncamp-plugins/marketplace");
        actions.push(`would run claude plugin marketplace add and plugin install for ${marketplace}`);
      }
    }
    return actions;
  }
  const previous = await readManifest(base);
  const previouslyCreated = new Set<string>(Array.isArray(previous.created) ? previous.created : []);
  const mcpHosts = new Set<string>(Array.isArray(previous.mcp_hosts) ? previous.mcp_hosts : []);
  await installRuntime(source, runtime, actions);
  for (const host of selected) {
    if (host === "codex") {
      const file = path.join(base, ".codex/config.toml");
      let text = "";
      try {
        text = await readFile(file, "utf8");
      } catch {}
      const expected = mcpConfig(cli);
      const old = tomlSection(text, "mcp_servers.uncamp");
      if (
        old &&
        !old.includes("trace_runtime.mcp_server") &&
        !old.includes(JSON.stringify(cli)) &&
        !mcpHosts.has(host) &&
        !(
          old.includes(`command = ${JSON.stringify(expected.command)}`) &&
          old.includes(`args = [${JSON.stringify(cli)}, "mcp"]`)
        )
      ) {
        throw new Error("uncamp MCP server is already in use by another configuration");
      }
      const mcpMatches =
        old.includes(`command = ${JSON.stringify(expected.command)}`) &&
        old.includes(`args = [${JSON.stringify(cli)}, "mcp"]`);
      text = removeTomlSection(text, "mcp_servers.uncamp");
      text += `\n[mcp_servers.uncamp]\ncommand = ${JSON.stringify(expected.command)}\n`;
      text += `args = [${JSON.stringify(cli)}, "mcp"]\n`;
      text = removeTomlSection(text, "marketplaces.uncamp-local");
      text = removeTomlSection(text, 'plugins."uncamp@uncamp-local"');
      const marketplace = path.join(runtime, "plugins-build/marketplaces/uncamp");
      text += `\n[marketplaces.uncamp-local]\nsource_type = "local"\n`;
      text += `source = ${JSON.stringify(marketplace)}\n\n`;
      text += '[plugins."uncamp@uncamp-local"]\nenabled = true\n';
      await configEdit(file, text, actions);
      if (!mcpMatches || mcpHosts.has(host) || old.includes("trace_runtime.mcp_server")) mcpHosts.add(host);
      for (const rel of [".codex/AGENTS.md"]) {
        const result = await editRule(path.join(base, rel));
        if (result.changed) {
          actions.push(`edited ${path.join(base, rel)}${result.backup ? `; backup: ${result.backup}` : ""}`);
        }
      }
      await copySkills(source, skillRoot(base, host), created, previouslyCreated, actions, host);
    } else if (host === "cursor") {
      const file = path.join(base, ".cursor/mcp.json");
      const data = await readJson(file);
      const before = JSON.stringify(data);
      data.mcpServers ??= {};
      const old = data.mcpServers.uncamp;
      const expected = mcpConfig(cli);
      if (old && old.command !== expected.command && !isLegacyMcp(old) && !(old.args ?? []).includes(cli)) {
        throw new Error("uncamp MCP server is already in use by another configuration");
      }
      const matches = old?.command === expected.command && JSON.stringify(old.args) === JSON.stringify(expected.args);
      data.mcpServers.uncamp = expected;
      if (JSON.stringify(data) !== before) {
        const backup = await backupBeforeEdit(file);
        await writeJson(file, data);
        actions.push(`edited ${file}${backup ? `; backup: ${backup}` : ""}`);
      }
      if (!matches || mcpHosts.has(host) || isLegacyMcp(old)) mcpHosts.add(host);
      const plugin = path.join(base, ".cursor/plugins/local/uncamp");
      await mkdir(path.dirname(plugin), { recursive: true });
      await cp(path.join(runtime, "plugins-build/cursor"), plugin, { recursive: true, force: true });
      created.add(path.relative(base, plugin));
      actions.push(`copied Cursor plugin -> ${plugin}`);
      const result = await editRule(path.join(base, ".cursor/rules/uncamp.mdc"));
      if (result.changed) {
        const file = path.join(base, ".cursor/rules/uncamp.mdc");
        actions.push(`edited ${file}${result.backup ? `; backup: ${result.backup}` : ""}`);
      }
      await copySkills(source, skillRoot(base, host), created, previouslyCreated, actions, host);
    } else {
      const legacyFile = path.join(base, ".claude.json");
      const legacy = await readJson(legacyFile);
      if (isLegacyMcp(legacy.mcpServers?.uncamp)) {
        delete legacy.mcpServers.uncamp;
        if (!Object.keys(legacy.mcpServers).length) delete legacy.mcpServers;
        const backup = await backupBeforeEdit(legacyFile);
        await writeJson(legacyFile, legacy);
        actions.push(`edited ${legacyFile}${backup ? `; backup: ${backup}` : ""}`);
      }
      const market = path.join(base, ".uncamp-plugins/marketplace");
      await mkdir(path.dirname(market), { recursive: true });
      await cp(path.join(runtime, "plugins-build/marketplaces/uncamp"), market, { recursive: true, force: true });
      await writeJson(path.join(market, ".mcp.json"), { mcpServers: { uncamp: mcpConfig(cli) } });
      created.add(path.relative(base, market));
      actions.push(`copied Claude marketplace -> ${market}`);
      const marketplaceFailure = await runClaude(["plugin", "marketplace", "add", market, "--scope", "user"]);
      if (marketplaceFailure) actions.push(marketplaceFailure);
      const pluginFailure = await runClaude(["plugin", "install", "uncamp@uncamp-local", "--scope", "user"]);
      if (pluginFailure) actions.push(pluginFailure);
      const result = await editRule(path.join(base, ".claude/CLAUDE.md"));
      if (result.changed) {
        const file = path.join(base, ".claude/CLAUDE.md");
        actions.push(`edited ${file}${result.backup ? `; backup: ${result.backup}` : ""}`);
      }
      await copySkills(source, skillRoot(base, host), created, previouslyCreated, actions, host);
    }
    actions.push(`installed ${host}`);
  }
  created.add(".uncamp/runtime");
  const exactCreated = [...created];
  const previousCreated = Array.isArray(previous.created) ? previous.created : [];
  const manifest = {
    hosts: [...new Set([...(Array.isArray(previous.hosts) ? previous.hosts : []), ...selected])].sort(),
    mcp_hosts: [...mcpHosts],
    created: [...new Set([...previousCreated, ...exactCreated])],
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
  const actions: string[] = [];
  if (dry) {
    for (const host of selected) {
      actions.push(`would uninstall ${host}`);
      actions.push(`would remove ${host} rule block`);
      for (const skill of skills) actions.push(`would move ${path.join(skillRoot(base, host), skill)} to Trash`);
    }
    for (const rel of manifest.created ?? []) actions.push(`would move ${path.join(base, rel)} to Trash`);
    return actions;
  }
  for (const host of selected) {
    if (host === "codex") {
      const file = path.join(base, ".codex/config.toml");
      let text = "";
      try {
        text = await readFile(file, "utf8");
      } catch {}
      const before = text;
      if (await exists(file)) {
        if (mcpHosts.has(host)) text = removeTomlSection(text, "mcp_servers.uncamp");
        text = removeTomlSection(text, "marketplaces.uncamp-local");
        text = removeTomlSection(text, 'plugins."uncamp@uncamp-local"');
        await configEdit(file, text, actions);
      }
      for (const rel of [".codex/AGENTS.md"]) {
        const result = await editRule(path.join(base, rel), true);
        if (result.changed) {
          actions.push(`edited ${path.join(base, rel)}${result.backup ? `; backup: ${result.backup}` : ""}`);
        }
      }
    } else if (host === "cursor") {
      const file = path.join(base, ".cursor/mcp.json");
      if (await exists(file)) {
        const data = await readJson(file);
        const before = JSON.stringify(data);
        if (mcpHosts.has(host) && data.mcpServers) delete data.mcpServers.uncamp;
        if (JSON.stringify(data) !== before) {
          const backup = await backupBeforeEdit(file);
          await writeJson(file, data);
          actions.push(`edited ${file}${backup ? `; backup: ${backup}` : ""}`);
        }
      }
      const ruleFile = path.join(base, ".cursor/rules/uncamp.mdc");
      const result = await editRule(ruleFile, true);
      if (result.changed) actions.push(`edited ${ruleFile}${result.backup ? `; backup: ${result.backup}` : ""}`);
      if ((await exists(ruleFile)) && onlyFrontmatter(await readFile(ruleFile, "utf8"))) {
        const moved = await trash(ruleFile);
        if (moved) actions.push(`moved empty Cursor rule to Trash: ${ruleFile} -> ${moved}`);
      }
    } else {
      const failed = await runClaude(["plugin", "uninstall", "uncamp@uncamp-local", "--scope", "user"]);
      if (failed) actions.push(failed);
      const marketFailed = await runClaude(["plugin", "marketplace", "remove", "uncamp-local", "--scope", "user"]);
      if (marketFailed) actions.push(marketFailed);
      const result = await editRule(path.join(base, ".claude/CLAUDE.md"), true);
      if (result.changed) {
        const ruleFile = path.join(base, ".claude/CLAUDE.md");
        actions.push(`edited ${ruleFile}${result.backup ? `; backup: ${result.backup}` : ""}`);
      }
    }
    actions.push(`uninstalled ${host}`);
  }
  const skillPaths = new Set<string>(
    selected.flatMap((host) => skills.map((skill) => path.join(skillRoot(base, host), skill))),
  );
  const owned = new Set<string>((manifest.created ?? []).map((rel: string) => path.resolve(base, rel)));
  const remainingHosts = (manifest.hosts ?? []).filter(
    (host: string) => !selected.includes(host as (typeof selected)[number]),
  );
  const targets = [...owned].filter(
    (target) =>
      (target === path.join(base, ".uncamp/runtime") && !remainingHosts.length) ||
      (target === path.join(base, ".uncamp-plugins/marketplace") && selected.includes("claude")) ||
      (target === path.join(base, ".cursor/plugins/local/uncamp") && selected.includes("cursor")) ||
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
  } else {
    const file = await writeManifest(base, { ...manifest, hosts: remainingHosts, created: remaining });
    actions.push(`updated install manifest -> ${file}`);
  }
  return actions;
}
export async function configureProject(project: string, agents: string[]) {
  const root = path.resolve(project);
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
  const root = path.resolve(project);
  await writePreferences(root, { configured: false, agents: [] });
  for (const rel of ["AGENTS.local.md", "CLAUDE.local.md", ".cursor/rules/uncamp.mdc"]) {
    const file = path.join(root, rel);
    const result = await editRule(file, true);
    if (result.changed && onlyFrontmatter(await readFile(file, "utf8"))) await trash(file);
  }
  await removeProject(defaultIndexPath(), root);
  return ["removed uncamp project wiring"];
}
