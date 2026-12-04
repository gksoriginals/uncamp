# Engineering guide

uncamp is a plugin for coding-agent harnesses. It has four parts:

1. **Skills** (`skills/`): when to use uncamp and how to reason. They describe principles, never resource-type lists.
2. **Agent rule** (`agent-rules/project-rule.md`): one line in each host's project instructions that points the agent at the skills. `node dist/scripts/sync.js` writes it into `AGENTS.md`, `CLAUDE.md` and `.cursor/rules/uncamp.mdc`.
3. **MCP server** (`src/mcp/server.ts`, run as `uncamp mcp`): project memory, workload notes, preferences, and two mechanics. See [MCP interface](mcp-interface.md).
4. **Harness-native UI**: the agent shows everything in its own chat. There is no app, no CLI and no hooks.

Principle: the coding agent decides; uncamp's code only does mechanics. [The abstraction audit](abstraction-audit.md) lists every module and why it stays.

## Install

`uncamp install|uninstall [--host codex,claude,cursor] [--dry-run]` (`src/cli.ts`, `src/setup.ts`) copies the package to `~/.uncamp/runtime` and registers the MCP server (`node ~/.uncamp/runtime/dist/cli.js mcp`), plugin, skills and rule per host: Claude as the `uncamp@uncamp-local` plugin from `~/.uncamp-plugins/marketplace`; Codex through `~/.codex/config.toml` (`[mcp_servers.uncamp]`, the `uncamp-local` marketplace and plugin); Cursor through `~/.cursor/mcp.json` and the local plugin under `~/.cursor/plugins/local/uncamp`. Every host config file it edits is backed up first (`*.uncamp-backup-<time>`). Uninstall removes only what install recorded in `~/.uncamp/install-manifest.json` and keeps project records. Host opt-outs are stored in `~/.uncamp/host-opt-outs.json` (`{"hosts":["cursor"]}`) and combined with `UNCAMP_DISABLED_HOSTS` (comma-separated, case-insensitive). Uninstall still runs for opted-out hosts. Host data is in `plugins/uncamp/uncamp-install.json`; `node dist/scripts/sync.js` generates the host bundles and `--check` verifies the committed rule outputs. v1 hosts are Claude Code, Codex and Cursor; Gemini CLI and Antigravity bundles are later work.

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

- `trash.py`: never-delete prefixes and home folders, uncamp-state protection, project scope, tracked or dirty git paths, linked worktrees, suppressions, fingerprint recheck. Moves go to macOS Trash; nothing is unlinked.
- `workloads.py`: process facts and identity matching; stops only after a fresh identity check, SIGTERM to the process group when the whole group is the workload, then SIGKILL after the grace period.
- `approvals.py`: exact path + fingerprint approvals stored in memory.
- `core.py`: atomic writes, locks, redaction of credential shapes, record validation.

## Tests and evals

- `src/test/`: unit tests (`npm test`). `tests/acceptance/`: black-box checks of the stdio MCP server, install/uninstall (`pip install -r tests/acceptance/requirements.txt`, then `python3 -m unittest discover -s tests/acceptance`).
- `evals/run.py`: offline stub and reference evals.
- `evals/e2e/`: live sessions on Codex, Claude Code and Cursor against the installed uncamp (see [e2e eval](e2e-eval.md)). The older `evals/live` runners targeted the Python runtime and were retired with it (see git history before the uncamp port).
