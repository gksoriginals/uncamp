# Trace.app

Native SwiftUI macOS app; minimum target macOS 14. The app is a local project and memory browser, setup surface, and agent-assisted review client. It does not authorize or perform cleanup.

## Build

```bash
cd app
brew install xcodegen   # once
xcodegen generate
open Trace.xcodeproj    # Run (⌘R) on My Mac
```

For local dogfood installation or packaging, see `scripts/install-app.sh` and `scripts/package-dmg.sh` at the repository root. An approved install moves the exact prior build Products directory and `/Applications/Trace.app` bundle to macOS Trash after fingerprint checks, then installs and launches the new version. The shared never-delete rule still protects all other Applications and paths inside the Trace bundle ([ADR-0061](../docs/adr/0061-trash-managed-trace-app-updates.md)).

## Current surfaces

### User action inventory and CLI migration

The app must retain each action below as the UI moves to the versioned `tracectl` contract. “Remaining” means the current app path stays enabled until its CLI equivalent and replacement check land; it is not a removed feature.

| User action | Current implementation | Target CLI command | Migration status |
| --- | --- | --- | --- |
| Setup: select agent, skill opt-ins, default agent, project roots, opt-outs, protected paths, background review | `SetupDraft`, `AppDatabase`, `SkillInstaller` | `tracectl init --json` plus a preference/config contract | Remaining: current setup still writes app state and invokes `SkillInstaller` |
| Setup: save and start; configure selected project roots | `AppModel.finishSetup`, `TraceStore.seedProjectsFromSelectedRoots` | `tracectl init --project PATH --host HOST --mode MODE --json` | Remaining: not routed; existing behavior remains |
| Open Home, Settings, item memory, and window commands | SwiftUI navigation and `AppModel.openMain` | UI-only | Retained in Swift |
| Refresh project index and memory; update local activity, sessions, totals | `TraceStore` plus `MarkdownStore` parsing of index, memory, queue, and session files | `tracectl status --json` and a future project-surface read contract | Partial: the totals pill now uses `TraceCLIClient`; the Home corpus parser remains in Swift |
| Scan for unconfigured project discoveries | `ProjectDiscovery` and `AgentProbe` | A project discovery/read contract under `tracectl status --json` or `doctor --json` | Remaining: current local discovery remains |
| Configure or dismiss a discovered project | `AppModel.configureDiscoveredProject`, `dismissDiscoveredProject`, `SkillInstaller`, settings/index writers | `tracectl init --project ... --json` or `tracectl prefs ... --json` | Remaining: current behavior remains |
| Change project mode to record-only or default | `AppModel.setProjectMode`; `TraceStore` updates index metadata; `SkillInstaller` wires standard rules | `tracectl prefs set-mode --project PATH --mode MODE --json` | Partial: preference write is CLI-owned; standard rule installation and the index mirror remain in Swift |
| Unconfigure project and restore a dismissed discovery | `SkillInstaller.unwireProject`, `TraceStore.removeProject` / `setOptedOut` | `tracectl uninstall --project PATH --json`; `tracectl prefs ... --json` | Remaining: current behavior remains |
| Ignore an Item / Actions row; restore it from Ignored items | Swift projects suppression keys; reads/writes were in `SuppressedItems` / `ProjectPreferences` | `tracectl prefs suppress|unsuppress --project PATH ... --json`; `prefs get` reads ignored items | Partial: preference read/write is CLI-owned; key expansion remains Swift |
| Keep a workload kind | Previously `ProjectPreferences.keepWorkloadKind` | `tracectl prefs keep-workload --project PATH --kind KIND --json` | Migrated: app calls the CLI and shared `preferences.py` persists the value |
| Read detailed item memory and revise its instruction | `MarkdownStore`, `ItemMemoryUpdate`, `SkillComposer`, agent adapters | `tracectl items --project-root PATH --json` for read; no CLI revision command yet | Remaining: current read and agent-assisted append path remain |
| Run a review for one project or all permitted projects, stop/cancel it, inspect the result | `RunConductor`, `SessionSupervisor`, Cursor ACP / Codex app-server adapters, run history | `tracectl run --project PATH --agent HOST --json` (or a scoped all-project form) | Remaining: no CLI review launcher; current adapter behavior remains |
| Optional hourly background review while app is open | `BackgroundReview` schedules `RunConductor` | Same future `tracectl run` contract | Remaining: current app-owned scheduling remains |
| Cleanup/Trash proposals and execution | Review proposal cards are informational; the current app does not Trash or execute them | No app cleanup command; authorization remains harness-owned under ADR-0058 | Retained as an informational surface; no execution action is offered |
| Settings: appearance, add/remove roots, per-project opt-out, agent/skill preferences, protected paths, background review | `SettingsView`, `TraceStore`, `AppDatabase` | `tracectl prefs ... --json` | Remaining: current app database and writers remain |
| Status pill totals and contract compatibility check | `TraceStatusTotals` | `tracectl status --json` | Migrated to `TraceCLIClient` |
| Diagnose install state | No dedicated app action today | `tracectl doctor --json` | No UI action today; CLI contract remains available |
| Install/setup and uninstall buttons | Setup uses `SkillInstaller`; there is no uninstall button today | `tracectl init --json` / `tracectl uninstall --json` | Remaining: setup still uses the legacy app installer; no uninstall UI is currently offered |

The current CLI boundary is `TraceCLIClient`: it resolves the installed `~/.local/bin/tracectl` first, accepts `TRACECTL_PATH` as an explicit fallback, applies a timeout, ignores unknown JSON fields, and rejects unsupported contract major versions. Status totals and project preference reads/writes use this boundary. The inventory above is the migration checklist; rows marked remaining or partial retain their existing behavior. No action has been removed.

- **Setup:** four-step setup for agents and their skills, project roots, guardrails, and saving configuration. It has no fixed storage-category selector; agent memory determines tracked items.
- **Home:** tracked project cards show unique item category icons next to the project name in a compact horizontal preview, one per distinct symbol, as many as fit; `+N` counts items without a displayed icon. Expanding animates representative icons into their vertical Item / Actions rows, where every item retains its own icon. Rows show the current instruction on one truncated line, skipping a leading past-status sentence such as “Removed on…” when a forward-looking instruction follows. Historical outcomes do not appear as current actions, and full instructions remain available in the memory view. The top project by latest Trace change starts expanded; the rest start compact. Click any summary to toggle details. Projects sort by latest Trace memory or cleanup-journal change, followed by projects with no recorded changes in their existing index order. Unconfigured discoveries appear in Settings, where they can be configured or dismissed. Projects without sessions have no empty-state text or icon. A compact bottom-left pill expands in place to show the aggregate totals from `tracectl status --json` ([ADR-0075](../docs/adr/0075-ui-simplification.md)).
- **Local refresh:** scans for project discoveries when the window becomes active and refreshes indexed memory while the app is active every 15 seconds. This is a local read and does not invoke an agent.
- **Item editing:** each row opens its detailed memory for reading and editing through the selected agent, which appends an item-memory revision. The Home action summary is read-only; the app does not directly edit skill-owned memory.
- **Run:** asks the selected agent to review the listed project scope and write memory receipts/proposals, then displays informational proposal cards. The scope can be one project or all permitted indexed projects. The app does not Trash, execute proposals, or provide in-app restore.
- **Settings:** appearance (System, Light, Dark), selected roots and opt-outs, an Unconfigured projects discovery list, agent and per-agent skill preferences, protected paths, and optional background review. Retention and decide-later notification controls are not exposed because no corresponding runtime behavior is implemented.
- **Window controls:** Home controls float over the canvas without top or bottom bar backgrounds. The layout reserves clear space so controls never overlap scrolling content, including when the totals pill is expanded. On macOS 26+, subtle Liquid Glass capsules surround the deferred-notes/settings group and the totals pill; Reduce Transparency uses an opaque outlined fallback. Project cards stay opaque. Totals come from the versioned `tracectl status --json` response. Home has no manual refresh button; local refresh runs automatically and shows a small progress indicator. Earlier macOS uses a light material fallback. Scroll indicators are hidden across the app's scrollable surfaces.
- **Optional background review:** when enabled, reviews indexed projects hourly while the app process is running. It never enacts cleanup and stops when the app quits.

App-agent work uses the Cursor ACP or Codex app-server adapters. Session state streams through the supervisor; permissions, cancellation, and resumable session IDs are handled by the adapter/supervisor path. Availability and authentication depend on the installed host.

## Data ownership

- Inputs: `~/.trace/index.md` (or legacy `index.json`) and each configured project's `.trace/memory/` and deferred-choice file.
- App-owned state: `~/Library/Application Support/Trace/`, including SQLite settings, journals, and run history.
- Project skills own Item / Actions memory and project index updates. The app owns its database; neither writer should overwrite the other's records.
- `.trace/` is local project state and is not a cleanup target.

Current behavior is implemented across `TraceStore`, `RunConductor`, `SkillComposer`, `BackgroundReview`, and the services listed in the action inventory. The current incomplete migration is tracked there. Product history and superseded designs are indexed in [ADRs](../docs/adr/README.md).
