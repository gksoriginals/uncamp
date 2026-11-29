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
| `trace_get_project_guidance` | Search current situation-based recommendations and return candidates |
| `trace_record_project_guidance` | Create or compare-and-swap revise a scoped recommendation |
| `trace_record_verified_outcome` | Record an already completed, verified action using an idempotent operation id |

All project tools require the exact registered project root. A project that is unconfigured or opted out is rejected. Tool writes change Trace records only. They do not remove files, move files to Trash, stop containers or processes, or authorize those actions.

`trace_get_project_guidance` returns a resource identity and all of its current recommendations. Every recommendation contains `situation`, `recommendation`, `scope`, `conditions`, `rechecks`, `evidence`, and `sources`. `trace_record_project_guidance` writes or compare-and-swap revises that same schema; no global action/why guidance fields or older guidance format are accepted. Completed actions use the separate outcome tool.

## Host configuration

The installer registers `trace` with Codex, Cursor and Claude Code using each host's native MCP config. It launches `trace_runtime.mcp_server` over stdio through `uv`, with the packaged runtime on `PYTHONPATH`. Host skill bundles omit the `tracectl` executable and legacy helper scripts; the native app and installer CLI is installed separately. `uv` is a required install dependency; registration failure fails installation before host skills/rules are written. Uninstall removes only the Trace-owned entry and preserves other host servers and settings.

The registration is shared by the host's desktop and terminal client when they read the same native config. Codex, Cursor and Claude Code are the currently supported/tested hosts. Other hosts must not be described as supported for Trace MCP until their native registration and live evaluation pass.

## Lifecycle boundary

SessionStart and SessionEnd hooks execute outside agent MCP calls. Their small host adapters call the shared lifecycle runtime directly to open/close sessions, capture baselines and stop eligible session-owned processes. SessionStart context points the agent to `trace_note_workload` for workload bookkeeping. Agent-invoked Trace operations do not call `tracectl`.

The native Trace app keeps its JSON `tracectl` contract for installer, app projection and app preference operations. `tracectl` no longer dispatches helper commands used by agent skills. See [CLI contract](cli-contract.md) for the app boundary.

## Validation

`cli/trace_runtime/tests/test_mcp_server.py` exercises tool discovery and record operations over stdio. `evals/live/run_guidance_mcp.py --agent {codex|cursor|claude}` checks tool registration and situation selection through the host terminal CLI. `evals/live/run_guidance_mcp_mutations.py --agent {codex|cursor|claude} --operation revision` checks a live create/update flow and verifies compare-and-swap, preservation of the unrelated recommendation, and no project-file edits. App-server testing for Codex uses `--surface app-server`.
