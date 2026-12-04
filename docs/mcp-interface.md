# uncamp MCP interface

uncamp exposes one agent-facing data interface: its local stdio MCP server. Skills explain when to call tools and how to reason over their results. MCP tools provide project memory and context, record facts, and perform two safe mechanics; the agent makes every decision. There is no CLI fallback.

## Tools

| Tool | Purpose |
| --- | --- |
| `uncamp_setup_project` / `uncamp_remove_project` | Add or remove uncamp's project wiring for the current host |
| `uncamp_clear_project_memory` | Move this project's memory directory to macOS Trash (explicit user ask only) |
| `uncamp_list_memory` | List the current memory entries (id, name, kind, location, file, summary, decision, user_confirmed) |
| `uncamp_view_memory` | Show one entry: its markdown note, recommendations and revision history |
| `uncamp_edit_memory` | Write a new revision of an entry (history kept); refused without a `user:` source and on a stale `base_event_id` |
| `uncamp_delete_memory` | Move every note of an entry to the Trash and forget its resource identity; refused without a `user:` source |
| `uncamp_get_project_status` | Project mode, preferences and current memory items |
| `uncamp_get_project_guidance` | The project memory catalogue, or chosen items in full by id |
| `uncamp_record_project_guidance` | Create or compare-and-swap revise a scoped recommendation, including per-resource end-of-task decisions |
| `uncamp_record_verified_outcome` | Record an already completed action after uncamp checks it against the machine |
| `uncamp_note_workload` | Record a live PID's identity and purpose; opens the session |
| `uncamp_get_session_status` | The current or named session and its noted workloads |
| `uncamp_stop_workload` | Stop a noted workload after a fresh identity check (SIGTERM, wait, SIGKILL; children included) |
| `uncamp_move_to_trash` | Move one exact project path to macOS Trash after approval, mode, protected-path, git and fingerprint checks |
| `uncamp_finish_session` | Close the session and report which noted workloads are still running; stops nothing |
| `uncamp_review_project` | Mode, suppressions, memory items with approvals, standing approvals |
| `uncamp_get_project_preferences` / `uncamp_update_project_preferences` | Read or change mode and item suppressions |

All project tools require the exact registered project root. A project that is unconfigured or opted out is rejected. Most tools only read or write uncamp records. Two do mechanics the agent has already decided on: `uncamp_stop_workload` and `uncamp_move_to_trash`. No tool decides what to keep or stop, and recorded guidance never authorizes an action.

`uncamp_get_project_guidance` does not judge relevance; the agent does. Called without `item_ids` it returns the catalogue: every current item with its `id`, `name`, `kind`, `location` and the situations its recommendations cover. The agent decides which items bear on its task and calls again with those `item_ids` to get each item in full; unknown ids come back in `missing`. `location_prefix` narrows the catalogue to items under a directory (absolute or project-relative). An empty catalogue means the project has no guidance yet. A fetched item carries its resource identity and all of its current recommendations. Every recommendation contains `situation`, `recommendation`, `scope`, `conditions`, `rechecks`, `evidence`, and `sources`. `uncamp_record_project_guidance` writes or compare-and-swap revises that same schema; no global action/why guidance fields or older guidance format are accepted. Completed actions use the separate outcome tool.

`uncamp_record_verified_outcome` takes the item, an `outcome` (`moved`, `restored`, `kept`, `kept_always`, `skipped`, `failed`, `nothing_to_clean`, `tool_removed`, `stopped`, `restarted`), a free-length `summary` and at least one `evidence` entry. uncamp fills in what it already knows instead of asking the agent to retype it: for `stopped`/`restarted` it builds the process identity from a workload noted with `uncamp_note_workload` (pass `workload_pid`), including the absolute executable captured when the workload was noted. It then checks the claim: `moved` needs `trash_destination` to exist and the source to be gone, a stopped process must no longer be running, and `tool_removed` needs `tool`. The operation id is derived from the item, outcome and session unless given, so a retry returns `already_recorded` instead of a duplicate. Errors say what to pass.

## Host configuration

Every host runs one shared runtime at `~/.uncamp/runtime`: the `trace_runtime` package and its own uv-built venv. The server command is `~/.uncamp/runtime/venv/bin/python -m trace_runtime.mcp_server` with `PYTHONPATH=~/.uncamp/runtime`, so nothing is resolved on each start. Codex and Cursor get that entry in their native MCP config. Claude Code gets it inside the uncamp plugin (`uncamp@uncamp-local`), together with the skills; there is no `~/.claude.json` entry, and the plugin's tools appear as `mcp__plugin_uncamp_uncamp__*`. `uv` is required to build the runtime; if it cannot be built, installation fails before host skills or rules are written. Uninstall removes only the uncamp-owned entry and preserves other host servers and settings.

The registration is shared by the host's desktop and terminal client when they read the same native config. Codex, Cursor and Claude Code are the currently supported/tested hosts. Other hosts must not be described as supported for uncamp MCP until their native registration and live evaluation pass.

## Lifecycle boundary

Coding agents use project instructions and skills to decide when to call uncamp MCP. Workload notes capture process identity and purpose. The decision about what happens to a workload at the end of the task is a memory item the agent writes and follows. After following its decisions and recording outcomes, the agent calls `uncamp_finish_session`, which closes the record without signaling any workload.

## Validation

`tests/acceptance/test_mcp_server.py` exercises tool discovery, record operations, saved memory and the four memory tools over stdio against `node dist/cli.js mcp`. Live host checks run through `evals/e2e/` (the older `evals/live` MCP runners targeted the Python runtime and were retired with it).
