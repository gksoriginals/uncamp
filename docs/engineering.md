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

Everything lives under the project's `.uncamp/` (linked worktrees share the primary checkout's state):

- `preferences.json`: suppressed items, enabled agents.
- `memory/`: append-only memory events and their Markdown projection: guidance items (including each resource's end-of-task decision) and verified outcomes.
- `sessions/`: one record per agent session: noted workloads with identity and purpose, start and end, and at finish which noted workloads were still running.

The project index at `~/.uncamp/index.md` maps project roots to their memory.

## How a task flows

1. The agent starts something that keeps running and calls `uncamp_note_workload` (PID, purpose). uncamp stores the verified identity (PID, start time, process group, cwd, executable).
2. The agent reads memory with `uncamp_get_project_guidance`. If nothing covers the resource it investigates and records a decision with `uncamp_record_project_guidance`. A keep needs the user's explicit ask or a user-confirmed entry (`user:` source).
3. Before replying it follows each decision: `uncamp_stop_workload` (or the project's native stop) for what should stop, `uncamp_move_to_trash` for approved files, and `uncamp_record_verified_outcome` for each completed action. `uncamp_finish_session` closes the record.
4. When the user corrects a decision, the agent revises the memory item.

## Safety code

- `src/trash.ts`: never-delete prefixes and home folders, uncamp-state protection, project scope, tracked or dirty git paths, linked worktrees, suppressions, fingerprint recheck. Moves go to macOS Trash; nothing is unlinked.
- `src/workloads.ts`: process facts and identity matching; stops only after a fresh identity check, SIGTERM to the process group when the whole group is the workload, then SIGKILL after the grace period.
- `src/approvals.ts`: exact path + fingerprint approvals stored in memory.
- `src/core.ts`: atomic writes, locks, redaction of credential shapes, record validation.

## Tests and evals

- `src/test/`: unit tests (`npm test`). `tests/acceptance/`: black-box checks of the stdio MCP server, install/uninstall (`pip install -r tests/acceptance/requirements.txt`, then `python3 -m unittest discover -s tests/acceptance`).
- `evals/run.py`: offline stub and reference evals.
- `evals/e2e/`: live sessions on Codex, Claude Code and Cursor against the installed uncamp (see [e2e eval](e2e-eval.md)). The older `evals/live` runners targeted the Python runtime and were retired with it (see git history before the uncamp port).
