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
- **Home:** tracked project cards show item count, configured coding-agent icons, and reclaimed storage in their compact header. The top project by latest Trace change starts expanded; the rest start compact. Click any summary to toggle the existing Item / Actions content. Projects sort by latest Trace memory or cleanup-journal change, followed by projects with no recorded changes in their existing index order. Unconfigured project discoveries check selected roots and report repositories with recognized storage footprints; they do not inspect or clean those resources.
- **Local refresh:** scans for project discoveries when the window becomes active and refreshes indexed memory while the app is active every 15 seconds. This is a local read and does not invoke an agent.
- **Item editing:** action or detailed-memory edits go through the selected agent and append an item-memory revision. The app does not directly edit skill-owned memory.
- **Run:** asks the selected agent to review the listed project scope and write memory receipts/proposals, then displays informational proposal cards. The scope can be one project or all permitted indexed projects. The app does not Trash, execute proposals, or provide in-app restore.
- **Settings:** appearance (System, Light, Dark), selected roots and opt-outs, agent and per-agent skill preferences, protected paths, and optional background review. Retention and decide-later notification controls are not exposed because no corresponding runtime behavior is implemented.
- **Window controls:** Home controls float over the canvas without top or bottom bar backgrounds. The layout reserves clear space so controls never overlap scrolling cards. On macOS 26+, subtle Liquid Glass capsules surround the Tracked/Unconfigured picker, deferred-notes/settings group, and bottom status group; project cards stay opaque. The bottom status shows only a storage icon and reclaimed amount, with an accessible text label. Home has no manual refresh button; local refresh runs automatically and shows a small progress indicator. Earlier macOS uses a light material fallback. Scroll indicators are hidden across the app's scrollable surfaces.
- **Optional background review:** when enabled, reviews indexed projects hourly while the app process is running. It never enacts cleanup and stops when the app quits.

App-agent work uses the Cursor ACP or Codex app-server adapters. Session state streams through the supervisor; permissions, cancellation, and resumable session IDs are handled by the adapter/supervisor path. Availability and authentication depend on the installed host.

## Data ownership

- Inputs: `~/.trace/index.md` (or legacy `index.json`) and each configured project's `.trace/memory/` and deferred-choice file.
- App-owned state: `~/Library/Application Support/Trace/`, including SQLite settings, journals, and run history.
- Project skills own Item / Actions memory and project index updates. The app owns its database; neither writer should overwrite the other's records.
- `.trace/` is local project state and is not a cleanup target.

Current behavior is implemented in `TraceStore`, `RunConductor`, `SkillComposer`, and `BackgroundReview`. Product history and superseded designs are indexed in [ADRs](../docs/adr/README.md).
