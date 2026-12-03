# Trace engineering guide

This guide describes the implementation in this repository: the macOS app, agent-facing MCP server, shared Python runtime, host adapters, project records, and main lifecycle flows.

## System shape

Trace has four cooperating layers:

1. **Agent-facing layer:** the `trace`, `trace-hygienic-setup`, `trace-session-end`, and `trace-memory-writer` skills provide instructions to the coding-agent harness. Host adapters receive lifecycle events and enqueue small cues.
2. **Local runtime:** `cli/trace_runtime/` contains the MCP server, app CLI contract, and Python code for project state, session lifecycle, measurements, resource identities, safety checks, recovery, and memory records.
3. **macOS app:** `app/Trace/` is a SwiftUI window app. Its `TraceCLIClient` calls `tracectl` with JSON, and `TraceStore` projects the response into UI models. The app owns its own settings and presentation database; it is not the writer for project memory or session records.
4. **Agent MCP interface:** `cli/trace_runtime/mcp_server.py` exposes project setup/removal, exact project-memory clearing, project status, session status, insights, review, workload bookkeeping, preferences, setup cues and shared guidance/outcome recording to Codex, Cursor and Claude Code desktop and terminal clients. Project memory clearing moves only `.trace/memory` to macOS Trash; other resource actions stay with the agent's native tools.

Trace.app embeds the installer source under `Contents/Resources/TraceInstaller`, so first-run setup does not depend on a separate checkout. Setup installs the always-available `/trace` workflow and the selected workflows, registers MCP with the chosen supported hosts, and then connects selected projects. The app continues to use the versioned CLI contract for its own read model and settings. Agents do not use that CLI.

The runtime is deliberately not a resource classifier. The coding-agent harness decides which resources matter, investigates unfamiliar resources, reads user context, and chooses any proposed action. The runtime supplies measurements, lifecycle provenance, stable identities, policy checks, and recordkeeping.

## Repository components

### Source layout and generated bundles

- `skills/` contains the four portable Agent Skill packages: each skill's `SKILL.md` and its skill-specific scripts or references. A host loads these task workflows when relevant; they hold the detailed steps, safety procedure, and any supporting tools for a Trace task.
- `cli/trace_runtime/` is the canonical Python runtime, native app CLI, MCP server, schemas, and runtime reference contracts. Host skill bundles include the shared runtime and MCP server but omit both legacy helper wrappers and the `tracectl` executable. The native installer separately installs `~/.local/bin/tracectl`; project installs retain their app-facing `.trace/bin/tracectl` shim.
- `plugins/trace/trace-install.json` defines package components, host capability profiles, and host package outputs; `plugins/trace/hosts/` contains host package instructions. `scripts/sync_plugins.py` generates host bundles in ignored `build/plugins/` and refreshes checked-in Trace mirrors.
- `agent-rules/` contains the canonical short, always-on project rules for coding-agent hosts. Both the project installer and CLI host-rule installer consume `project-rule.md`; generated runtime mirrors package that same source. Keep rules concise and put full workflows in `skills/`.
- `scripts/` contains the host and project installers, bundle generator, and app packaging tools. `cli/trace_runtime/tests/` exercises runtime and installer contracts.
- `build/plugins/` contains generated host package outputs. Do not edit them by hand; regenerate with `python3 scripts/sync_plugins.py --bundles-only`. Trace-owned `.agents/` files and project instruction files are generated mirrors from the canonical skills and `plugins/trace/` package inputs.


### macOS app

- `TraceApp.swift`, `RootView.swift`, `AppModel.swift`, and `Views/` implement setup, Home, project cards, settings, activity and session views.
- `TraceCLIClient.swift` is the app's process boundary. It resolves an installed CLI, accepts only JSON objects with a `trace.cli/*` contract and compatible major version, and turns nonzero command exits into UI errors.
- `AgentPath.swift` builds the agent process PATH from the current user's login shell and standard macOS executable locations. Login-shell discovery drains output safely and stops waiting after two seconds so shell startup configuration cannot indefinitely block app CLI calls.
- `TraceStore.swift` reads global CLI status and app preferences, then loads project-scoped status for session history. It builds the project's current Item / Actions view from compact activity and item rows.
- `AppDatabase.swift` writes app-only settings, action journal, session checkpoints and run history under `~/Library/Application Support/Trace/`.
- `AgentProbe.swift` and `SessionSupervisor.swift` probe supported agents.

The app can configure a discovered project, set its mode, suppress or restore items, set workload keep preferences, and set protected paths. The app is not a cleanup executor: disk actions are proposed and enacted by the coding agent using the CLI's guarded operations.

### Shared runtime and CLI

`cli/trace_runtime/contracts.py` defines the versioned JSON schemas (`trace.cli/*`, currently contract version 1.4); `cli/trace_runtime/cli_contract.py` implements the native app and installer commands: `init`, `status`, `projects`, `doctor`, `uninstall`, `prefs`, and `memory`. Contract errors use a command envelope with an error code and message. The `tracectl` command rejects agent operation commands; coding agents use MCP.

Agent project operations are MCP tools defined in `mcp_server.py`, including `trace_setup_project`, `trace_remove_project`, and `trace_clear_project_memory`. The CLI remains limited to installation, app projection, and app preference/memory editing. Skills use Trace MCP. The app validates the CLI JSON envelope and contract major version; it does not import Python modules or read private session files.

### Skills, installation and host adapters

`cli/trace_runtime/install_manifest.py` enumerates the canonical runtime, agent rules, and selected skills; it hashes their packaged files, writes a manifest, and lets `doctor` report stale or missing installs. `scripts/install-skills.sh` is the host installer entry point, and `scripts/install_project.py` installs project rule surfaces .

`plugins/trace/trace-install.json` holds host detection and capability data. `cli/trace_runtime/host_profiles.py` loads those profiles; `cli_contract.py` applies them during detection, configuration, and status operations. Standard mode uses the tracked rule surfaces supported by each host; local mode writes local rule files. Project opt-out prevents project wiring. Host opt-out state is stored separately from the install manifest.

The repository includes adapters/configuration for Codex, Claude, Cursor, Antigravity, Gemini, Copilot, Devin/Windsurf, Cline, Roo, Amp, OpenCode, Aider, Goose, Kiro, Zed, Junie, and Factory. Detection and instruction surfaces differ by host. MCP registration and live evaluation currently cover Codex, Claude Code, and Cursor; other hosts do not receive agent data operations until native MCP registration is implemented. Host names and capability tiers are data in `plugins/trace/trace-install.json`; they are not equivalent promises that every host provides Trace MCP.


## State ownership and layout

### Per-project state

Project-local runtime data lives under `.trace/`, except that linked worktrees resolve to the primary checkout's shared Trace state. The main records include:

- `preferences.json` — project mode, suppressed items and kept workload kinds.
- memory records under `.trace/memory/` — append-only JSONL events plus a Markdown projection for project Item / Actions and outcome history.
- `sessions/` — per-session record documents, workload notes, host identity bindings, and resumable window history.
- `state/` — compressed session baseline sidecars, kept separate from the normal agent-facing read path.
- `bin/tracectl` and installed skill files — project-local CLI shim and shared runtime.
- `tmp/` — transient input and log workspace used by agent workflows.

The Python runtime writes project state. Event history is append-oriented; current Item / Actions rows are projections from active events and their revisions. Revising an instruction adds a new event linked to the previous event rather than erasing the earlier one. Cleanup outcomes are separate records from instructions and do not grant future cleanup permission.

### Host and app state

Host install manifests, opt-outs, CLI run handles, and global app preferences live under `~/.trace/`. The app database lives under Application Support and is written by the app. Project preferences are exposed through the CLI contract and mirrored into app state only where the app needs a global project index or presentation setting.

## Session lifecycle

An agent logs a live PID through `trace_note_workload`. Trace records current process identity and opens a measurement window if needed. Measurements that started after work began are marked partial. Explicit setup observations go in the project setup cue inbox and are reviewed via `trace_review_project`.

While finishing, the agent checks its task effects and their native lifecycle. The agent verifies cleanup and uses `trace_record_verified_outcome` to record it. `trace_finish_session` closes the window and records available measurements. An abandoned session can be closed as an incomplete record during review. Both paths leave resource actions to the agent.

## Measurements and interpretation

The session code defines these measured metrics:

| Metric | Dimension | Meaning |
| --- | --- | --- |
| Processes | Workloads | Count of session-owned PIDs supplied to the point capture; session-start also stores a separate process identity baseline |
| Ports | Workloads | No port probe is implemented; this field currently reads as zero |
| Memory bytes | Health | RSS summed for the supplied session-owned PIDs |
| CPU percent | Health | CPU readings summed for the supplied session-owned PIDs |
| Disk bytes | Storage | Captured project storage reading, adjusted by measured extra growth where available |

Health compares start and end values using per-metric noise floors; it is a baseline comparison, not a general Mac health score. The score is the percentage of metrics within their thresholds. Storage also records measured cache and scratch growth, changed project entries and explicit cache-path evidence. Reading budgets and unreadable paths can produce partial or unknown results. Platform cache roots are measurement scopes; their names do not determine whether an item should be removed.

Host token use is recorded only where transcript or host data is available. Trace also reports its own measured tool-context token estimates when supported. Missing usage remains unknown rather than being treated as zero evidence of work.

## Memory and Item / Actions

Memory events are validated against the shared schema logic, redacted for common credential shapes, and appended to the project's event history. Event fields can describe the resource identity and location, the action instruction, reasoning, evidence IDs, user conditions, project consumers, session attribution, review status, resource observations, proposals, cleanup receipts and explicit approvals.

The Item / Actions table is a current-state projection. A revised instruction references its prior event ID through `correction_of`, preserving the previous version. Suppressions are stored in project preferences and hide matching rows from display and agent action. Resource kinds are selected by the harness and can be recorded as categories; the runtime does not ship a fixed cleanup taxonomy as policy.

## Disk safety and recovery

Disk operations pass through shared safety code in `trash.py` and the CLI helpers. The runtime checks project scope, durable Trace-state protection (with a narrow exception for exact descendants of project `.trace/tmp/`), never-touch paths, suppression, record-only mode, path identity/fingerprint, Git tracked/dirty state where relevant, and explicit or exact standing approval. A path is fingerprinted again at action time. The operation moves the item to macOS Trash and records a receipt; it does not permanently unlink the item.

Linked-worktree review includes checks for active processes, unpushed commits and ignored files unique to the worktree. Recovery helpers can preserve or restore eligible content from Trace rescue storage. Space accounting reports allocated bytes and free-space effects. These checks provide evidence and guardrails; they do not choose a cleanup candidate on the user's behalf.

## App flow

On launch, `TraceStore` loads app settings and app-owned journals, reads the app-facing `tracectl status` contract, and projects projects, compact activity, current items, decide-later records and totals. It reads status for each project to populate detailed session history. Project setup and preference mutations call the app/installer CLI and refresh the projection. Coding-agent operations use MCP instead.

## Project setup, opt-out and uninstall

`init` installs selected skills for detected or explicit hosts, installs the shared CLI and its manifest, and can wire a project to chosen hosts and mode. It is designed to be repeatable. `doctor` checks the installed bundle against manifest hashes and reports repair commands. The app's project discovery identifies candidate repositories and lets a user configure, dismiss or untrack them.

Projects can be configured as `default` or `record_only`. Record-only mode allows evidence and memory recording but blocks cleanup actions; `default` still requires explicit user approval for the exact removal. Project opt-out prevents Trace project instructions from being installed or used for that project. Host integrations can be disabled independently.

`uninstall` removes Trace wiring and moves installed Trace files to Trash. Project Trace records are retained by default. Purging records is a distinct explicit operation guarded by `--yes` and the Trash safety checks.

## Evaluation and verification code

`cli/trace_runtime/tests/` contains unit and contract tests for the runtime, session contracts, memory, approvals, explicit session close and CLI behavior. On macOS, `python3 scripts/check-app.py` compiles and runs the app's current CLI-backed projection and Activity acceptance checks with a fixture CLI. `evals/` contains reference behaviors, fixture cases, harness/grader code and optional live scenarios. Fixture checks do not by themselves establish a successful live end-to-end session with every host.

## Key source files

- `cli/trace_runtime/cli_contract.py` — app CLI contracts, host detection, install/configure/status and command parsing.
- `cli/trace_runtime/session_lifecycle.py` — session start/end, process identity resolution and close behavior.
- `cli/trace_runtime/session.py` — session records, baselines, metrics and health scoring.
- `cli/trace_runtime/workloads.py` — process facts, ownership planning, identity checks and signaling.
- `cli/trace_runtime/storage.py` — project/cache/scratch measurements and footprint accounting.
- `cli/trace_runtime/memory.py` — append-only event history and current item projection.
- `cli/trace_runtime/preferences.py` and `cli/trace_runtime/approvals.py` — project mode, suppressions, keep preferences and approval matching.
- `cli/trace_runtime/trash.py` — Trash, fingerprints, never-touch checks, rescue and linked-worktree assessment.
- `cli/trace_runtime/record_queue.py` — setup cues and deferred decisions.
- `app/Trace/Services/TraceCLIClient.swift` and `app/Trace/Store/TraceStore.swift` — app/runtime boundary and read projection.
- `scripts/sync_plugins.py` — generated plugin bundle synchronization.
