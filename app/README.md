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

## First launch

Install the Trace CLI and selected skills before opening the app. From a Trace checkout, run `./scripts/install-skills.sh --host auto` (or select a host explicitly). Then open Trace: Setup detects supported agents, lets you choose skills and project roots, and uses the same `tracectl init` installer to configure them. If an install step fails, Setup stays open and shows the error so you can fix it and retry.

## Current surfaces

### User action inventory and CLI migration

The app retains its existing user actions while `tracectl` owns the project read model and resource operations. Swift decodes contract JSON and presents it; it does not scan project roots, parse memory Markdown, mirror mode, or persist suppressions.

| Action | Before CLI migration | `tracectl` route | Status |
| --- | --- | --- | --- |
| Select agents, skills, project roots, protected paths, and background review | `SetupDraft`, `ProjectDiscovery`, and Swift settings persistence | `tracectl init --host HOST --skills LIST --json`; `tracectl prefs app-set --key KEY --value JSON --json` | Migrated via tracectl |
| Configure or unconfigure a selected project | Swift project installer and direct project index writes | `tracectl init --project PATH --project-only --host HOST --mode local --json`; `tracectl uninstall --project PATH --json` | Migrated via tracectl |
| Read Home projects, Item / Actions, sessions, activity, Decide-later, and totals | Swift Markdown/JSONL parsers and local activity projection | `tracectl status --json` (or `tracectl status --project PATH --json`) | Migrated via tracectl |
| Scan for project suggestions and unconfigured discoveries | Swift `ProjectDiscovery` filesystem scanner | `tracectl projects scan --json` | Migrated via tracectl |
| Dismiss, restore, or stop tracking a project | Swift discovery state and index writes | `tracectl projects dismiss|restore|untrack --path PATH --json` | Migrated via tracectl |
| Change a project's Record only / Clean up mode | Swift project preference mirror and reconciliation writes | `tracectl prefs set-mode --project PATH --mode MODE --json`; project wiring through `tracectl init` | Migrated via tracectl |
| Ignore an Item / Actions row, restore it, or view ignored rows | Swift suppression-key expansion and preference-file reads/writes | `tracectl prefs suppress-item|unsuppress|get --project PATH ... --json` | Migrated via tracectl |
| Keep a workload kind | Swift project preference writer | `tracectl prefs keep-workload --project PATH --kind KIND --json` | Migrated via tracectl |
| Read item memory and revise its instruction | Swift memory parser and writer | `tracectl status --project PATH --json`; `tracectl memory set --project PATH --item ID --base-event-id EVENT_ID --json` | Migrated via tracectl |
| Start, inspect, or cancel a review; schedule optional background review | ACP/app-server adapters, Swift run conductor, and timer | `tracectl run start|status|cancel --json`; `tracectl run start --background --project PATH --agent HOST --json` | Migrated via tracectl |
| Inspect cleanup proposals and outcomes | Informational UI assembled from local memory files | `tracectl status --json`; consent and enactment remain harness-owned under ADR-0058 | Migrated via tracectl |
| Change app appearance | `AppDatabase` setting | No CLI route; appearance is local UI state | app-only UI (appearance) |

The current CLI boundary is `TraceCLIClient`: it resolves the installed `~/.local/bin/tracectl` first, accepts `TRACECTL_PATH` as an explicit fallback, applies a timeout, ignores unknown JSON fields, and rejects unsupported contract major versions. Native SwiftUI remains the presentation layer. The app does not carry ACP/app-server review adapters, project discovery/file parsing, duplicated mode or suppression writes, or app-side Trash execution.

- **Setup:** four-step setup for agents and their skills, project roots, guardrails, and saving configuration. It has no fixed storage-category selector; agent memory determines tracked items.
- **Home:** tracked project cards show unique item category icons next to the project name in a compact horizontal preview, one per distinct symbol, as many as fit; `+N` counts items without a displayed icon. Expanding animates representative icons into their vertical Item / Actions rows, where every item retains its own icon. Rows show the current instruction on one truncated line, skipping a leading past-status sentence such as “Removed on…” when a forward-looking instruction follows. Historical outcomes do not appear as current actions, and full instructions remain available in the memory view. The top project by latest Trace change starts expanded; the rest start compact. Click any summary to toggle details. Projects sort by latest Trace memory or cleanup-journal change, followed by projects with no recorded changes in their existing index order. Unconfigured discoveries appear in Settings, where they can be configured or dismissed. Projects without sessions have no empty-state text or icon. A compact bottom-left pill expands in place to show the aggregate totals from `tracectl status --json` ([ADR-0075](../docs/adr/0075-ui-simplification.md)).
- **Local refresh:** calls `tracectl projects scan --json` for suggestions/discoveries and `tracectl status --json` for Home while the app is active. These are local CLI reads and do not invoke an agent.
- **Item editing:** each row opens its detailed memory for reading and editing through the selected agent, which appends an item-memory revision. The Home action summary is read-only; the app does not directly edit skill-owned memory.
- **Run:** asks the selected agent to review the listed project scope and write memory receipts/proposals, then displays informational proposal cards. The scope can be one project or all permitted indexed projects. The app does not Trash, execute proposals, or provide in-app restore.
- **Settings:** appearance (System, Light, Dark), selected roots and opt-outs, an Unconfigured projects discovery list, agent and per-agent skill preferences, protected paths, and optional background review. Retention and decide-later notification controls are not exposed because no corresponding runtime behavior is implemented.
- **Window controls:** Home controls float over the canvas without top or bottom bar backgrounds. The layout reserves clear space so controls never overlap scrolling content, including when the totals pill is expanded. On macOS 26+, subtle Liquid Glass capsules surround the deferred-notes/settings group and the totals pill; Reduce Transparency uses an opaque outlined fallback. Project cards stay opaque. Totals come from the versioned `tracectl status --json` response. Home has no manual refresh button; local refresh runs automatically and shows a small progress indicator. Earlier macOS uses a light material fallback. Scroll indicators are hidden across the app's scrollable surfaces.
- **Optional background review:** when enabled, reviews indexed projects hourly while the app process is running. It never enacts cleanup and stops when the app quits.

App review starts through the CLI's headless Cursor/Codex launchers. The app polls and cancels by CLI run ID and shows the returned status and log tail. Other configured hosts do not yet have a CLI headless launcher.

## Data ownership

- Inputs: `~/.trace/index.md` (or legacy `index.json`) and each configured project's `.trace/memory/` and deferred-choice file.
- App-owned state: `~/Library/Application Support/Trace/`, including SQLite settings, journals, and run history.
- Project skills own Item / Actions memory and project index updates. The app owns its database; neither writer should overwrite the other's records.
- `.trace/` is local project state and is not a cleanup target.

Current behavior is implemented across `TraceStore` (contract decoding), `TraceCLIClient`, `SessionSupervisor`, `BackgroundReview`, and the services listed in the action inventory. Product history and superseded designs are indexed in [ADRs](../docs/adr/README.md).
