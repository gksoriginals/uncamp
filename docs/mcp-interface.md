# Trace MCP interface

Trace exposes one agent-facing data interface: its local stdio MCP server. Skills explain when to call tools and how to reason over their results. MCP tools provide project memory and context, record facts, and perform two safe mechanics; the agent makes every decision. There is no CLI fallback.

## Tools

| Tool | Purpose |
| --- | --- |
| `trace_setup_project` / `trace_remove_project` | Add or remove Trace's project wiring for the current host |
| `trace_clear_project_memory` | Move this project's memory directory to macOS Trash (explicit user ask only) |
| `trace_get_project_status` | Project mode, preferences and current memory items |
| `trace_get_project_guidance` | The project memory catalogue, or chosen items in full by id |
| `trace_record_project_guidance` | Create or compare-and-swap revise a scoped recommendation, including per-resource end-of-task decisions |
| `trace_record_verified_outcome` | Record an already completed action after Trace checks it against the machine |
| `trace_note_workload` | Record a live PID's identity and purpose; opens the session |
| `trace_get_session_status` | The current or named session and its noted workloads |
| `trace_stop_workload` | Stop a noted workload after a fresh identity check (SIGTERM, wait, SIGKILL; children included) |
| `trace_move_to_trash` | Move one exact project path to macOS Trash after approval, mode, protected-path, git and fingerprint checks |
| `trace_finish_session` | Close the session and report which noted workloads are still running; stops nothing |
| `trace_review_project` | Mode, suppressions, memory items with approvals, standing approvals |
| `trace_get_project_preferences` / `trace_update_project_preferences` | Read or change mode and item suppressions |

All project tools require the exact registered project root. A project that is unconfigured or opted out is rejected. Most tools only read or write Trace records. Two do mechanics the agent has already decided on: `trace_stop_workload` and `trace_move_to_trash`. No tool decides what to keep or stop, and recorded guidance never authorizes an action.

`trace_get_project_guidance` does not judge relevance; the agent does. Called without `item_ids` it returns the catalogue: every current item with its `id`, `name`, `kind`, `location` and the situations its recommendations cover. The agent decides which items bear on its task and calls again with those `item_ids` to get each item in full; unknown ids come back in `missing`. `location_prefix` narrows the catalogue to items under a directory (absolute or project-relative). An empty catalogue means the project has no guidance yet. A fetched item carries its resource identity and all of its current recommendations. Every recommendation contains `situation`, `recommendation`, `scope`, `conditions`, `rechecks`, `evidence`, and `sources`. `trace_record_project_guidance` writes or compare-and-swap revises that same schema; no global action/why guidance fields or older guidance format are accepted. Completed actions use the separate outcome tool.

`trace_record_verified_outcome` takes the item, an `outcome` (`moved`, `restored`, `kept`, `kept_always`, `skipped`, `failed`, `nothing_to_clean`, `tool_removed`, `stopped`, `restarted`), a free-length `summary` and at least one `evidence` entry. Trace fills in what it already knows instead of asking the agent to retype it: for `stopped`/`restarted` it builds the process identity from a workload noted with `trace_note_workload` (pass `workload_pid`), including the absolute executable captured when the workload was noted. It then checks the claim: `moved` needs `trash_destination` to exist and the source to be gone, a stopped process must no longer be running, and `tool_removed` needs `tool`. The operation id is derived from the item, outcome and session unless given, so a retry returns `already_recorded` instead of a duplicate. Errors say what to pass.

## Host configuration

Every host runs one shared runtime at `~/.trace/runtime`: the `trace_runtime` package and its own uv-built venv. The server command is `~/.trace/runtime/venv/bin/python -m trace_runtime.mcp_server` with `PYTHONPATH=~/.trace/runtime`, so nothing is resolved on each start. Codex and Cursor get that entry in their native MCP config. Claude Code gets it inside the Trace plugin (`trace@trace-local`), together with the skills; there is no `~/.claude.json` entry, and the plugin's tools appear as `mcp__plugin_trace_trace__*`. `uv` is required to build the runtime; if it cannot be built, installation fails before host skills or rules are written. Uninstall removes only the Trace-owned entry and preserves other host servers and settings.

The registration is shared by the host's desktop and terminal client when they read the same native config. Codex, Cursor and Claude Code are the currently supported/tested hosts. Other hosts must not be described as supported for Trace MCP until their native registration and live evaluation pass.

## Lifecycle boundary

Coding agents use project instructions and skills to decide when to call Trace MCP. Workload notes capture process identity and purpose. The decision about what happens to a workload at the end of the task is a memory item the agent writes and follows. After following its decisions and recording outcomes, the agent calls `trace_finish_session`, which closes the record without signaling any workload.

## Validation

`cli/trace_runtime/tests/test_mcp_server.py` exercises tool discovery and record operations over stdio. `evals/live/run_guidance_mcp.py --agent {codex|cursor|claude}` checks tool registration and situation selection through the host terminal CLI. `evals/live/run_guidance_mcp_mutations.py --agent {codex|cursor|claude} --operation revision` checks a live create/update flow and verifies compare-and-swap, preservation of the unrelated recommendation, and no project-file edits. App-server testing for Codex uses `--surface app-server`.
