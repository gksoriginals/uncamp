# Engineering guide

Trace is a plugin for coding-agent harnesses. It has four parts:

1. **Skills** (`skills/`): when to use Trace and how to reason. They describe principles, never resource-type lists.
2. **Agent rule** (`agent-rules/project-rule.md`): one line in each host's project instructions that points the agent at the skills. `scripts/sync_rules.py` writes it into `AGENTS.md`, `CLAUDE.md` and `.cursor/rules/trace.mdc`.
3. **MCP server** (`cli/trace_runtime/mcp_server.py`): project memory, workload notes, preferences, and two mechanics. See [MCP interface](mcp-interface.md).
4. **Harness-native UI**: the agent shows everything in its own chat. There is no app, no CLI and no hooks.

Principle: the coding agent decides; Trace's code only does mechanics. [The abstraction audit](abstraction-audit.md) lists every module and why it stays.

## Install

`python3 scripts/setup.py install|uninstall [--host auto|all|h1,h2] [--dry-run] [--json] [--purge-records]` drives `cli/trace_runtime/setup.py`. Install builds the shared runtime at `~/.trace/runtime` (uv venv), installs skills, rules and the MCP registration per host (Claude as the `trace@trace-local` plugin; Codex and Cursor through their native MCP config, with the Codex plugin refreshed when registered and Cursor's local plugin under `~/.cursor/plugins/local/trace`), strips legacy Trace hook registrations with a `*.trace-backup-*` copy (`legacy_hooks.py`), and moves old Trace leftovers (hook runtime, an old `tracectl` shim, old app data under `~/Library`) to the Trash. An old Trace app bundle is only reported. Uninstall removes only what install created and keeps project records unless `--purge-records` is given. Host capabilities are data in `plugins/trace/trace-install.json`. `scripts/sync_plugins.py` generates the host bundles under `build/plugins/`.

## Per-project state

Everything lives under the project's `.trace/` (linked worktrees share the primary checkout's state):

- `preferences.json`: mode (`default` or `record_only`), suppressed items, enabled agents.
- `memory/`: append-only memory events and their Markdown projection: guidance items (including each resource's end-of-task decision) and verified outcomes.
- `sessions/`: one record per agent session: noted workloads with identity and purpose, start and end, and at finish which noted workloads were still running.

The project index at `~/.trace/index.md` maps project roots to their memory.

## How a task flows

1. The agent starts something that keeps running and calls `trace_note_workload` (PID, purpose). Trace stores the verified identity (PID, start time, process group, cwd, executable).
2. The agent reads memory with `trace_get_project_guidance`. If nothing covers the resource it investigates and records a decision with `trace_record_project_guidance`. A keep needs the user's explicit ask or a user-confirmed entry (`user:` source).
3. Before replying it follows each decision: `trace_stop_workload` (or the project's native stop) for what should stop, `trace_move_to_trash` for approved files, and `trace_record_verified_outcome` for each completed action. `trace_finish_session` closes the record.
4. When the user corrects a decision, the agent revises the memory item.

## Safety code

- `trash.py`: never-delete prefixes and home folders, Trace-state protection, project scope, tracked or dirty git paths, linked worktrees, record-only mode, suppressions, fingerprint recheck. Moves go to macOS Trash; nothing is unlinked.
- `workloads.py`: process facts and identity matching; stops only after a fresh identity check, SIGTERM to the process group when the whole group is the workload, then SIGKILL after the grace period.
- `approvals.py`: exact path + fingerprint approvals stored in memory.
- `core.py`: atomic writes, locks, redaction of credential shapes, record validation.

## Tests and evals

- `cli/trace_runtime/tests/`: unit and stdio MCP tests (install `cli/trace_runtime/mcp-requirements.txt` to run the MCP ones).
- `evals/run.py`: offline stub and reference evals.
- `evals/live/run_skill_triggers.py`: live, skill-only sessions on Codex, Claude Code and Cursor in throwaway `/tmp` projects with hooks off; see [skill-trigger results](skill-trigger-eval.md) and [release gates](release-gates.md).
