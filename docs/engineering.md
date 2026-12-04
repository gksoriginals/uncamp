# Engineering guide

uncamp is a plugin for coding-agent harnesses. It has four parts:

1. **Skills** (`plugin/skills/`): when to use uncamp and how to reason. They describe principles, never resource-type lists. Edit them in place.
2. **Agent rule** (`rules/project-rule.md`): one always-on line that points the agent at the skills. Install writes it into each host's instructions file; `npm run sync` writes it into `plugin/rules/uncamp.mdc` and this repo's own `AGENTS.md`, `CLAUDE.md` and `.cursor/rules/uncamp.mdc`.
3. **MCP server** (`src/mcp/server.ts`, run as `uncamp mcp`): project memory, workload notes, preferences, and two mechanics. See [MCP interface](mcp-interface.md).
4. **Harness-native UI**: the agent shows everything in its own chat. There is no app and there are no hooks; the `uncamp` CLI only installs, uninstalls and runs the MCP server.

Principle: the coding agent decides; uncamp's code only does mechanics. [The abstraction audit](abstraction-audit.md) lists every module and why it stays.

## Layout

```
rules/project-rule.md        the one-line agent rule (canonical)
plugin/skills/               the four skills (canonical; edit in place)
src/                         CLI, MCP server, install mechanics; src/scripts/sync.ts generates the files below
plugin/                      plugin package for all three hosts: skills/ (canonical) plus generated
                             .claude-plugin/, .codex-plugin/, .cursor-plugin/ manifests, .mcp.json,
                             mcp.json, rules/uncamp.mdc and README.md
.claude-plugin/marketplace.json   Claude Code marketplace for this repo (plugin source ./plugin)
.agents/plugins/marketplace.json  Codex marketplace for this repo (plugin source ./plugin)
```

`npm run sync` regenerates the plugin manifests, MCP config, Cursor rule, plugin README, both marketplace files and the managed rule blocks from `rules/` and `package.json`. CI runs `node dist/scripts/sync.js --check` and fails on drift, a stale generated file, or a skill that is missing or lacks its YAML frontmatter (`name` and `description`). The committed MCP entry runs `npx -y uncamp@<version> mcp`, so installing straight from the repo marketplace works once that version is on npm.

## Install

`uncamp install|uninstall [--host codex,claude,cursor] [--dry-run]` (`src/cli.ts`, `src/setup.ts`) copies the package to `~/.uncamp/runtime`, writes a local marketplace to `~/.uncamp-plugins/marketplace` (the plugin package with its MCP entry pinned to `node ~/.uncamp/runtime/dist/cli.js mcp`), and sets up each host.

### Install surfaces

Each host gets exactly what its plugin system does not already cover. Checked on Claude Code 2.1, Codex CLI 0.166 and the Cursor CLI (December 2026):

| Host | From the plugin | In the home folder | Why |
| --- | --- | --- | --- |
| Claude Code | skills, MCP server (`claude plugin install uncamp@uncamp-local`) | rule in `~/.claude/CLAUDE.md` | a plugin cannot add always-loaded instructions |
| Codex | skills, MCP server (`codex plugin add uncamp@uncamp-local`) | rule in `~/.codex/AGENTS.md` | same; Codex loads a plugin's skills and `.mcp.json` once the plugin is added |
| Cursor | rule only, for the Cursor app (`~/.cursor/plugins/local/uncamp`) | MCP in `~/.cursor/mcp.json`, skills in `~/.cursor/skills`, rule in `~/.cursor/rules/uncamp.mdc` | the Cursor CLI does not load local plugins, so it needs the home-folder copies |

Earlier versions also copied the skills into `~/.claude/skills` and `~/.agents/skills` and wrote `[mcp_servers.uncamp]` into `~/.codex/config.toml`; install moves those copies to the Trash and removes that table when it upgrades.

Every host config file uncamp edits itself is backed up first (`*.uncamp-backup-<time>`); the `claude` and `codex` plugin commands edit their own settings. Uninstall removes only what install recorded in `~/.uncamp/install-manifest.json` and keeps project records. Host opt-outs are stored in `~/.uncamp/host-opt-outs.json` (`{"hosts":["cursor"]}`) and combined with `UNCAMP_DISABLED_HOSTS` (comma-separated, case-insensitive). Uninstall still runs for opted-out hosts. Host facts live in `src/setup.ts` and `src/install/hosts.ts`. v1 hosts are Claude Code, Codex and Cursor; Gemini CLI and Antigravity are later work.

## Per-project state

Canonical project resolution is shared across all operations. Linked worktrees use primary-checkout state; ordinary disk actions remain inside the selected checkout. Project opt-out overrides configuration.

- `preferences.json`: configured flag, harnesses and explicit user protections.
- `memory/<resource>.md`: current natural-language guidance.
- `memory/.history/<resource>.md/<hash>.md`: previous note text, only when it changes.
- `sessions/<session-id>.json`: noted identities, task decisions and completion results.

There is no global project index, persistent standing approval store, heuristic resource matching or separate outcome log. The CLI only installs, uninstalls and runs MCP. Existing legacy files stay untouched and are not migrated.

## Task flow

1. Note a task-created resource through `uncamp_note_resource`; read the returned memory catalogue and fetch relevant Markdown notes.
2. Judge current identity, conditions and consumers. Record the task decision; write reusable guidance only when warranted.
3. Perform native lifecycle actions and report verification evidence. Identity-checked stops and approved Trash moves save their results automatically.
4. Finish only after resources are resolved; missing evidence or contradictory live state blocks successful closure.

Safety mechanics remain in `trash.ts` and `workloads.ts`; atomic writes, locks, state-path checks and redaction are in `core.ts`. See [MCP](mcp-interface.md), [memory](item-memory.md) and [completion](cleanup-records.md).

## Validation

The source build removes obsolete emitted JavaScript whose owning TypeScript file no longer exists, so stale modules/tests cannot leak into packages or test discovery after a rewrite. This is generated code maintenance, not project-resource retirement.

`npm test`, `npm run test:acceptance`, `npm run check:sync`, `npm pack --dry-run`. Acceptance uses Python's standard library to exercise stdio MCP and simulated-HOME install/uninstall; macOS CI exercises native Trash. Historical reference evals remain frozen historical checks, not current live acceptance. Live coding-agent smoke results must identify the exact local build and observed action/machine-state evidence.
