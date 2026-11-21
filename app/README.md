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

- **Setup:** four-step setup for agents and their skills, project roots, guardrails, and saving configuration. It has no fixed storage-category selector; agent memory determines tracked items.
- **Home:** a top-centered Projects / Insights segmented control switches between tracked project cards and full-page resource insights ([ADR-0067](../docs/adr/0067-top-centered-home-navigation.md)). Project cards show unique item category icons next to the project name in a compact horizontal preview, one per distinct symbol, as many as fit; `+N` counts items without a displayed icon. Expanding animates representative icons into their vertical Item / Actions rows, where every item retains its own icon. Rows show the current instruction on one truncated line, skipping a leading past-status sentence such as “Removed on…” when a forward-looking instruction follows. Historical outcomes do not appear as current actions, and full instructions remain available in the memory view. The top project by latest Trace change starts expanded; the rest start compact. Click any summary to toggle details. Projects sort by latest Trace memory or cleanup-journal change, followed by projects with no recorded changes in their existing index order. Unconfigured discoveries appear in Settings, where they can be configured or dismissed.
- **Local refresh:** scans for project discoveries when the window becomes active and refreshes indexed memory while the app is active every 15 seconds. This is a local read and does not invoke an agent.
- **Item editing:** each row opens its detailed memory for reading and editing through the selected agent, which appends an item-memory revision. The Home action summary is read-only; the app does not directly edit skill-owned memory.
- **Run:** asks the selected agent to review the listed project scope and write memory receipts/proposals, then displays informational proposal cards. The scope can be one project or all permitted indexed projects. The app does not Trash, execute proposals, or provide in-app restore.
- **Settings:** appearance (System, Light, Dark), selected roots and opt-outs, an Unconfigured projects discovery list, agent and per-agent skill preferences, protected paths, and optional background review. Retention and decide-later notification controls are not exposed because no corresponding runtime behavior is implemented.
- **Window controls:** Home controls float over the canvas without top or bottom bar backgrounds. The layout reserves clear space so controls never overlap scrolling content. On macOS 26+, subtle Liquid Glass capsules surround the deferred-notes/settings group and top-centered Projects/Insights switch; Reduce Transparency uses an opaque outlined fallback. Project cards stay opaque. Insights fills the Home canvas and leads with recorded outcomes by resource type, workload stops, setup changes, and storage moved to Trash. Task-scoped CPU, GPU, memory, temperature and battery observations appear as supporting evidence with project, time and scope. No latest-actions feed, scan or model call is added. Home has no manual refresh button; local refresh runs automatically and shows a small progress indicator. Earlier macOS uses a light material fallback. Scroll indicators are hidden across the app's scrollable surfaces.
- **Optional background review:** when enabled, reviews indexed projects hourly while the app process is running. It never enacts cleanup and stops when the app quits.

App-agent work uses the Cursor ACP or Codex app-server adapters. Session state streams through the supervisor; permissions, cancellation, and resumable session IDs are handled by the adapter/supervisor path. Availability and authentication depend on the installed host.

## Data ownership

- Inputs: `~/.trace/index.md` (or legacy `index.json`) and each configured project's `.trace/memory/` and deferred-choice file.
- App-owned state: `~/Library/Application Support/Trace/`, including SQLite settings, journals, and run history.
- Project skills own Item / Actions memory and project index updates. The app owns its database; neither writer should overwrite the other's records.
- `.trace/` is local project state and is not a cleanup target.

Current behavior is implemented in `TraceStore`, `RunConductor`, `SkillComposer`, and `BackgroundReview`. Product history and superseded designs are indexed in [ADRs](../docs/adr/README.md).
