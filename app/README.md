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
- **Home:** tracked project cards show unique item category icons next to the project name in a compact horizontal preview, one per distinct symbol, as many as fit; `+N` counts items without a displayed icon. Configured coding-agent icons and reclaimed storage remain in the header. Expanding animates representative icons into their vertical Item / Actions rows, where every item retains its own icon. Rows show the current instruction on one truncated line, skipping a leading past-status sentence such as “Removed on…” when a forward-looking instruction follows. Historical outcomes do not appear as current actions, and full instructions remain available in the memory view. The top project by latest Trace change starts expanded; the rest start compact. Click any summary to toggle details. Projects sort by latest Trace memory or cleanup-journal change, followed by projects with no recorded changes in their existing index order. Unconfigured project discoveries check selected roots and report repositories with recognized storage footprints; they do not inspect or clean those resources.
- **Local refresh:** scans for project discoveries when the window becomes active and refreshes indexed memory while the app is active every 15 seconds. This is a local read and does not invoke an agent.
- **Item editing:** each row opens its detailed memory for reading and editing through the selected agent, which appends an item-memory revision. The Home action summary is read-only; the app does not directly edit skill-owned memory.
- **Run:** asks the selected agent to review the listed project scope and write memory receipts/proposals, then displays informational proposal cards. The scope can be one project or all permitted indexed projects. The app does not Trash, execute proposals, or provide in-app restore.
- **Settings:** appearance (System, Light, Dark), selected roots and opt-outs, agent and per-agent skill preferences, protected paths, and optional background review. Retention and decide-later notification controls are not exposed because no corresponding runtime behavior is implemented.
- **Window controls:** Home controls float over the canvas without top or bottom bar backgrounds. The layout reserves clear space so controls never overlap scrolling cards. On macOS 26+, subtle Liquid Glass capsules surround the Tracked/Unconfigured picker, deferred-notes/settings group, and bottom status group; all share a 36pt height and system opacity/transparency preferences. Reduce Transparency switches to an opaque outlined surface. Project cards stay opaque. The lower-corner status pill shows reclaimed storage and opens one rounded Resource Insights overlay contained within the Trace window, with local reclaimed totals and current project Item / Actions across resource types; it does not separate storage from other resources or trigger a scan/model call. Home has no manual refresh button; local refresh runs automatically and shows a small progress indicator. Earlier macOS uses a light material fallback. Scroll indicators are hidden across the app's scrollable surfaces.
- **Optional background review:** when enabled, reviews indexed projects hourly while the app process is running. It never enacts cleanup and stops when the app quits.

App-agent work uses the Cursor ACP or Codex app-server adapters. Session state streams through the supervisor; permissions, cancellation, and resumable session IDs are handled by the adapter/supervisor path. Availability and authentication depend on the installed host.

## Data ownership

- Inputs: `~/.trace/index.md` (or legacy `index.json`) and each configured project's `.trace/memory/` and deferred-choice file.
- App-owned state: `~/Library/Application Support/Trace/`, including SQLite settings, journals, and run history.
- Project skills own Item / Actions memory and project index updates. The app owns its database; neither writer should overwrite the other's records.
- `.trace/` is local project state and is not a cleanup target.

Current behavior is implemented in `TraceStore`, `RunConductor`, `SkillComposer`, and `BackgroundReview`. Product history and superseded designs are indexed in [ADRs](../docs/adr/README.md).
