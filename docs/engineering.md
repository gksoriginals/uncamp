# Trace implementation guide

This guide describes the current checkout. Source code defines behavior; this document records the observed boundaries and points to their implementations. Product intent and history remain in the [PRD](prd.md) and [ADRs](adr/README.md). ADRs preserve past decisions and may describe superseded behavior.

## Product boundaries

Trace manages local resources used or created by project work and coding agents: stored artifacts, active workloads, and project-local setup that affects resource use. It does not perform general Mac cleanup or system monitoring. Portable skills nudge the coding-agent harness to inspect, research, act with authorization and record outcomes. The harness chooses discovery and action tools from what the host and project provide. Trace's shared scripts handle wake/record coordination and safety-sensitive filesystem operations; they are not a process manager or a required inventory method. The native app configures projects, reads local memory, requests an optional agent review, and displays proposals. Consent and workload/cleanup enactment happen in the coding-agent harness.

Safety invariants:

- Never permanently delete or empty macOS Trash.
- Respect the never-delete/protected paths and per-item suppressions.
- Recheck the path fingerprint at action time. A proposal or prior outcome is not consent.
- `record_only` never Trashes. Session-owned workloads stop by default in either mode unless `keep_workload_kinds` says otherwise. Disk deletion in `default` still needs current approval or an exact path-and-fingerprint approval.
- Resolve linked worktrees to their primary checkout. Do not act on `.trace/` or Trace Application Support as cleanup resources.
- Uncertainty means ask in the harness and record the choice.

## Runtime surfaces

### Skills and shared helpers

The source skills are in `skills/{hygienic-setup,session-end-cleanup,memory-writer,trace}/`. Shared schemas, memory handling, project scope, hook queues, safety checks, Trash helpers, and `tracectl` live under `skills/shared/`. `tracectl init/status/doctor/uninstall/prefs` are the canonical versioned contract commands; see [cli-contract.md](cli-contract.md). `skills/install.sh` is a compatibility wrapper. `scripts/sync_plugins.py` generates checked-in host bundles and Trace-owned repository mirrors from `skills/hooks/`, `plugins/hooks-src/`, and the source skills. `skills/install_project.py` owns project wiring; `skills/trash_existing.py` is the package Trash boundary.

Hooks enqueue only. Project hooks are a self-contained copy of `enqueue.py`, `resolve_shared.py`, and `cue_context.py`. Cursor registers `sessionEnd` as well as `stop`. `tracectl drain-hooks` persists stranded cues into `.trace/pending-cues.jsonl` when no session is open. An agent that observed its own resource-relevant setup edit may call `tracectl setup-change-cue`; it records a relative path and session metadata only. `tracectl brief` is the short entry point. `session-start`, `note-workload --file`, and `session-end` record the baseline and stop session-owned workloads. Ownership is the noted tree or group, or a process that was not in the session-start baseline, started on or after session start, and has cwd under the project. Other processes started during the session are candidates and are not signaled. Cache paths for the session come from `--caches` JSON. `/tmp` scratch is by create or modify time. Home entry marks include a bounded nested timestamp probe so deep writes can be compared to a starting size; an incomplete probe affects reliability only when the changed resource is attributable. Unlinked unknown-start paths remain compact context and do not make storage partial. CLI output is attributed to the host session, or the sole open project session; otherwise it goes to `.trace/unattributed-usage.jsonl`, whose count appears in `session-status`. Without an ID, `session-status` selects the host-bound or most recent project session. See ADR-0071 and ADR-0073. Storage kind is the kind recorded on the item; path text does not select it (ADR-0072). `full-pass` drains cues and emits current Item / Actions, setup paths to inspect, coverage and Trash-only-copy risks. It does not scan project resources or return an inventory; the harness chooses how to inspect a project when its skills call for that work. `find-signals` is an optional, limited storage-facts shortcut, never an exhaustive inventory or decision engine. Full-pass is a handoff to the agent, not completion: the agent still walks records, researches unknown kinds, decides, records, and enacts only clear approvals. The installed project gate is checked before skill behavior can write or act.

The source of truth for the memory envelope and revisions is [the shared contract](../skills/shared/item-memory.md). Stable item IDs identify findings; multiple findings in one file require semantic anchors, while workload records use typed runtime URIs and exact identities. Skills append project memory and update the project index. The app does not write skill-owned memory directly; item edits are composed as agent tasks.

### macOS app

The app entry point and window lifecycle are in `app/Trace/TraceApp.swift` and `RootView.swift`. `TraceCLIClient` is the shared process boundary for versioned CLI JSON: installed `~/.local/bin/tracectl` is preferred, `TRACECTL_PATH` is the explicit fallback override, calls have a timeout, unknown JSON fields are tolerated, and incompatible contract major versions are rejected. The totals pill uses `tracectl status --json`; project preference reads and writes use `tracectl prefs`. The rest of the app still has its legacy backend: `TraceStore` reads the shared index and each project's memory/decision files, then computes current Item / Actions; `AppDatabase` owns settings, run history, and recovery journal. Do not describe the app as fully CLI-backed until the action inventory in [app/README.md](../app/README.md) is migrated.

`ProjectDiscovery` looks under selected roots for repositories and recognized storage footprints. It does not perform a whole-disk scan or clean discovered paths. Project setup writes local `.trace` state and hooks; standard project rules are an installer option.

`RunConductor` and `SkillComposer` create the agent review request. The review is scoped to listed projects, writes a coverage receipt even for a completed clean review, and may record verified cleanup proposals. The app turns eligible proposal records into informational cards. It never enacts Trash. Item memory edits use the same agent session pathway and append a revision through the memory-writer skill.

`BackgroundReview` is opt-in, hourly, and alive only while the app runs. It invokes project review and never enacts cleanup. Closing a window is separate from quitting the app; terminating the app cancels Trace-owned agent work.

The currently implemented app adapters are Cursor ACP and Codex app-server. Other host names in setup or installer code do not establish app session support.

## Data ownership and paths

| Data | Owner | Location |
| --- | --- | --- |
| Project index | Skills/bootstrap | `~/.trace/index.md` (app can read legacy `index.json`). |
| Item / Actions and evidence | Skills/memory writer | `<project>/.trace/memory/`. |
| Deferred choices | Skills; app reads and updates local status | `<project>/.trace/decide-later.md` (legacy JSON supported by parser). |
| Mode, suppressions, hooks, receipts | Skills/shared helpers and project setup | `<project>/.trace/`. |
| App settings, run history, recovery journal | App only | `~/Library/Application Support/Trace/` (or app-specific configured database path). |
| App update coordination | App | `<project>/.trace/item-edits/`. |

Never treat project `.trace/` as disposable. Memory is append-oriented: revisions link to prior instructions, and cleanup outcomes retain evidence of what occurred. Current rows are projections; historical events remain available locally.

## Agent sessions

`SessionSupervisor` owns a session and streams adapter events to the UI. `CursorACPAdapter` and `CodexAppServerAdapter` implement their respective protocols; `AgentAdapter` defines the common interface. The UI can reply to a permission request, cancel work, and resume using saved session identifiers. Do not describe this as a universal adapter: the other `AgentKind` cases are not app session adapters.

Run prompts are proposal-only. They instruct the agent to inspect the selected roots, write receipts/proposals, and avoid cleanup. Item-edit prompts limit writes to the listed memory/decision/index files and require conflict detection against the base event. App display of usage is not evidence of complete usage accounting; inspect the adapter and persistence path before making claims about totals.

## Installer and support boundaries

`skills/install.sh` installs host skills, optional project configuration, hooks, and the `tracectl` helper. Host plugins under `plugins/` package hook behavior. `scripts/install-app.sh` moves its exact prior build Products directory and `/Applications/Trace.app` bundle to macOS Trash with fingerprint rechecks before rebuilding and installing. The never-delete policy still protects the rest of `/Applications` and all contents beneath the Trace bundle. Check both installer branches and plugin manifests before making a support claim. `skills/install.sh --help` is the CLI option reference.

## Verification and docs

The required repository policy is [agent-policy.md](agent-policy.md). Fixture evals and shared checks live in `evals/` and `skills/shared/tests/`; a fixture pass is not a live end-to-end agent result. The design document is a visual/product exploration, not an implementation contract. The dogfood and live eval reports describe dated observations. Numbered ADRs are immutable historical records unless explicitly amended; update their index and current docs when implementation changes.
