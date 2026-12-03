# Trace MCP interface

Trace exposes one agent-facing data interface: its local stdio MCP server. Skills explain when to call tools and how to reason over their results. MCP tools provide project context and manage Trace records; the agent still chooses what applies and performs resource actions with its native OS tools. There is no `tracectl` fallback for agent operations.

## Tools

| Tool | Purpose |
| --- | --- |
| `trace_get_project_status` | Current project mode, preferences and Item / Actions records |
| `trace_get_session_status` | Current or named session record and usage summary |
| `trace_note_workload` | Record a PID and verified process identity for host SessionEnd handling; never stops it |
| `trace_get_project_insights` | Current project outcomes and resource insights |
| `trace_review_project` | Review current records, coverage, queued setup cues and reconciliation hints |
| `trace_get_project_preferences` | Read project preferences |
| `trace_update_project_preferences` | Update mode, keep-kind preference or item suppression |
| `trace_record_setup_change` | Queue a changed project-relative setup path for agent review |
| `trace_get_project_guidance` | List the project's guidance catalogue, or fetch chosen items in full by id |
| `trace_record_project_guidance` | Create or compare-and-swap revise a scoped recommendation |
| `trace_record_verified_outcome` | Record an already completed action after Trace checks it against the machine |

All project tools require the exact registered project root. A project that is unconfigured or opted out is rejected. Tool writes change Trace records only. They do not remove files, move files to Trash, stop containers or processes, or authorize those actions.

`trace_get_project_guidance` does not judge relevance; the agent does. Called without `item_ids` it returns the catalogue: every current item with its `id`, `name`, `kind`, `location` and the situations its recommendations cover. The agent decides which items bear on its task and calls again with those `item_ids` to get each item in full; unknown ids come back in `missing`. `location_prefix` narrows the catalogue to items under a directory (absolute or project-relative). An empty catalogue means the project has no guidance yet. A fetched item carries its resource identity and all of its current recommendations. Every recommendation contains `situation`, `recommendation`, `scope`, `conditions`, `rechecks`, `evidence`, and `sources`. `trace_record_project_guidance` writes or compare-and-swap revises that same schema; no global action/why guidance fields or older guidance format are accepted. Completed actions use the separate outcome tool.

`trace_record_verified_outcome` takes the item, an `outcome` (`moved`, `restored`, `kept`, `kept_always`, `skipped`, `failed`, `nothing_to_clean`, `tool_removed`, `stopped`, `stopped_default`, `restarted`), a free-length `summary` and at least one `evidence` entry. Trace fills in what it already knows instead of asking the agent to retype it: for `stopped`/`restarted` it builds the process identity from a workload noted with `trace_note_workload` (pass `workload_pid`), including the absolute executable captured when the workload was noted. It then checks the claim: `moved` needs `trash_destination` to exist and the source to be gone, a stopped process must no longer be running, and `tool_removed` needs `tool`. The operation id is derived from the item, outcome and session unless given, so a retry returns `already_recorded` instead of a duplicate. Errors say what to pass.

## Host configuration

Every host runs one shared runtime at `~/.trace/runtime`: the `trace_runtime` package and its own uv-built venv. The server command is `~/.trace/runtime/venv/bin/python -m trace_runtime.mcp_server` with `PYTHONPATH=~/.trace/runtime`, so nothing is resolved on each start. Codex and Cursor get that entry in their native MCP config. Claude Code gets it inside the Trace plugin (`trace@trace-local`), together with the skills and hooks; there is no `~/.claude.json` entry, and the plugin's tools appear as `mcp__plugin_trace_trace__*`. Host skill bundles and the runtime omit the `tracectl` executable and legacy helper scripts; the native app and installer CLI is installed separately. `uv` is required to build the runtime; if it cannot be built, installation fails before host skills or rules are written. Uninstall removes only the Trace-owned entry and preserves other host servers and settings.

The registration is shared by the host's desktop and terminal client when they read the same native config. Codex, Cursor and Claude Code are the currently supported/tested hosts. Other hosts must not be described as supported for Trace MCP until their native registration and live evaluation pass.

## Lifecycle boundary

SessionStart and SessionEnd hooks execute outside agent MCP calls. Their small host adapters call the shared lifecycle runtime directly to open/close sessions, capture baselines and stop eligible session-owned processes. SessionStart context points the agent to `trace_note_workload` for workload bookkeeping. Agent-invoked Trace operations do not call `tracectl`.

The native Trace app keeps its JSON `tracectl` contract for installer, app projection and app preference operations. `tracectl` no longer dispatches helper commands used by agent skills. See [CLI contract](cli-contract.md) for the app boundary.

## Validation

`cli/trace_runtime/tests/test_mcp_server.py` exercises tool discovery and record operations over stdio. `evals/live/run_guidance_mcp.py --agent {codex|cursor|claude}` checks tool registration and situation selection through the host terminal CLI. `evals/live/run_guidance_mcp_mutations.py --agent {codex|cursor|claude} --operation revision` checks a live create/update flow and verifies compare-and-swap, preservation of the unrelated recommendation, and no project-file edits. App-server testing for Codex uses `--surface app-server`.
