# Trace.app

Native SwiftUI macOS app; minimum target macOS 14. The app is a local project and memory browser, setup surface, and agent-assisted review client. It does not authorize or perform cleanup.

## Build

```bash
cd app
brew install xcodegen   # once
xcodegen generate
open Trace.xcodeproj    # Run (⌘R) on My Mac
```

For local dogfood installation or packaging, see `scripts/install-app.sh` and `scripts/package-dmg.sh` at the repository root. An approved install moves the exact prior build Products directory and `/Applications/Trace.app` bundle to macOS Trash after fingerprint checks, then installs and launches the new version. Rebuilding a DMG moves only its prior exact staging directory and DMG file to Trash before replacing them. `TRACE_BUILD_DIR` selects the DMG output directory. The shared never-delete rule still protects all other Applications and paths inside the Trace bundle ([ADR-0061](../docs/adr/0061-trash-managed-trace-app-updates.md)).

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
| Inspect cleanup proposals and outcomes | Informational UI assembled from local memory files | `tracectl status --json`; consent and enactment remain harness-owned under ADR-0058 | Migrated via tracectl |
| Change app appearance | `AppDatabase` setting | No CLI route; appearance is local UI state | app-only UI (appearance) |

The current CLI boundary is `TraceCLIClient`: it resolves the installed `~/.local/bin/tracectl` first, accepts `TRACECTL_PATH` as an explicit fallback, applies a timeout, ignores unknown JSON fields, and rejects unsupported contract major versions. Native SwiftUI remains the presentation layer. The app does not carry ACP/app-server review adapters, project discovery/file parsing, duplicated mode or suppression writes, or app-side Trash execution.

- **Setup:** four-step setup for agents and their skills, project roots, guardrails, and saving configuration. It has no fixed storage-category selector; agent memory determines tracked items.
- **Projects:** each tracked project has a direct sidebar destination. The native window title identifies the selected project. Item / Actions appear directly on the canvas with quiet separators rather than one enclosing card. Project path, configured agents, and mode explanation appear in the project-info popover. Mode changes, ignored-item restoration, unconfigure, detailed memory, and row actions remain available. Unconfigured discoveries stay in Settings. Project behavior follows [ADR-0091](../docs/adr/0091-compact-project-detail.md).
- **Insights:** shows verified positive outcomes in concise metric cards with exact values and units. The Project, Period, and Agent menus sit together in one compact row, each with a single selected value. Cards use a two-column layout when space allows, collapse to one column when narrow, and follow their content height rather than stretching to fill empty viewport space. A lone final card fills the row. Insights has no plots, duplicate filter controls, or persistent helper copy. It includes reliable completed sessions returned to baseline, in-tolerance readings, session-owned workloads stopped, and approved known-size items moved to Trash. Misses, partial/unscored sessions, kept workloads, setup cues, footprint readings, and token estimates are omitted. These records do not prove causation; Trash volume is labeled as moved to Trash, never as free space gained.
- **Local refresh:** calls `tracectl projects scan --json` for suggestions/discoveries and `tracectl status --json` for Home while the app is active. These are local CLI reads and do not invoke an agent. Refresh runs quietly without a persistent toolbar spinner; failures retain an explicit retry state.
- **Item editing:** each row opens its detailed memory for reading and editing through the selected agent, which appends an item-memory revision. The Home action summary is read-only; the app does not directly edit skill-owned memory.
- **Settings:** appearance (System, Light, Dark), selected roots and opt-outs, an Unconfigured projects discovery list, agent and per-agent skill preferences, and protected paths. Retention and decide-later notification controls are not exposed because no corresponding runtime behavior is implemented.
- **Window controls:** Insights is the first sidebar destination; each project opens directly from the Projects section. Settings is available through the app menu and standard macOS Settings command. Automatic refresh stays quiet without a persistent toolbar spinner; failures retain an explicit retry action. Keep sidebar selection and symbols on Trace's cobalt accent. Scrollable surfaces use system scroll behavior.

## Data ownership

- Inputs: `~/.trace/index.md` (or legacy `index.json`) and each configured project's `.trace/memory/` and deferred-choice file.
- App-owned state: `~/Library/Application Support/Trace/`, including SQLite settings, journals, and run history.
- Project skills own Item / Actions memory and project index updates. The app owns its database; neither writer should overwrite the other's records.
- `.trace/` is local project state and is not a cleanup target.

Current behavior is implemented across `TraceStore` (contract decoding), `TraceCLIClient`, `SessionSupervisor`, and the services listed in the action inventory. Product history and superseded designs are indexed in [ADRs](../docs/adr/README.md).
