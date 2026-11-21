# Trace.app (native macOS)

Full PRD surfaces in the main window ([ADR-0012](../docs/adr/0012-no-menu-bar-companion.md): no menu bar companion). **macOS 14+**. single fixed Forest / Steel glow theme, original Trace mark, agent badges (text + neutral glyphs until vendor logos are cleared).

## Install (dogfood)

Replace `/Applications/Trace.app` from a Release build (preferred while iterating):

```bash
./scripts/install-app.sh
```

Or build a DMG:

```bash
./scripts/package-dmg.sh
open build/dmg/Trace-dogfood.dmg
# Drag Trace → Applications, launch.
```

## Build from source

```bash
cd app
brew install xcodegen   # once
xcodegen generate
open Trace.xcodeproj    # Run (⌘R) on My Mac
```

## Surfaces

- **Setup:** initial agents/skills and project selection, guardrails, Save & first review.
- **Automatic refresh:** full local memory catch-up on launch/foreground and every five seconds while active, with a small dock loading indicator; no model call.
- **Trace:** Item / Actions cards with wrapped instructions, scoped agent editing and reclaimed totals; reads local records with no model call and shows no run logs.
- **Consent / Trash:** the coding agent harness asks and enacts. This app does not Execute Trash or show Move-to-Trash controls ([ADR-0058](../docs/adr/0058-harness-owned-consent-no-app-execute.md)). Trace has no in-app Restore; recovery is macOS Trash when agents moved something.
- **Settings:** project selection/removal/opt-outs, agents/skills, protected paths, retention and essential preferences; no Light/Dark/System switch.

No History, project-detail, raw-memory or separate queue/result/recovery destinations. Preserve the single fixed Forest / Steel glow theme and transparent window controls; no tooltips. Current Actions layout: [ADR-0025](../docs/adr/0025-home-rectangle-cards.md).

Focused activity contract checks:

```bash
swiftc app/Trace/Models/Models.swift app/Trace/Models/Activity.swift \
  app/Trace/Services/ProjectMode.swift app/Trace/Services/ProjectPreferences.swift \
  app/Trace/Services/TraceState.swift app/Trace/Services/SuppressedItems.swift \
  app/Trace/Services/CategoryRegistry.swift app/Trace/Services/ProjectDiscovery.swift \
  app/Trace/Services/ReconcileHint.swift app/Checks/ActivityChecks.swift \
  -framework CryptoKit -o build/activity-checks
./build/activity-checks

swiftc app/Trace/Models/Models.swift app/Trace/Models/Activity.swift \
  app/Trace/Services/ProjectMode.swift app/Trace/Services/ProjectPreferences.swift \
  app/Trace/Services/TraceState.swift app/Trace/Services/SuppressedItems.swift \
  app/Trace/Services/CategoryRegistry.swift app/Trace/Services/ProjectDiscovery.swift \
  app/Trace/Services/ReconcileHint.swift app/Checks/ProjectModeChecks.swift \
  -framework CryptoKit -o build/project-mode-checks
./build/project-mode-checks

swiftc -parse-as-library app/Checks/DiscoveryDismissChecks.swift -o build/discovery-dismiss-checks
./build/discovery-dismiss-checks
```

Quit ends owned agent work and any optional background review. Skills still work with the app closed.

## Data

- `~/.trace/index.md`
- `<project>/.trace/memory/*.md`, `decide-later.md`, `insights.md`
- App-only: `~/Library/Application Support/Trace/`

Install skills: `../skills/install.sh --project /path/to/project`

Save on an inline action or detailed-memory edit uses the selected coding agent and shows a loading icon and reported usage. The detailed-memory button reads locally and supports editing the latest full instruction. No chat UI. Current direction: [ADR-0032](../docs/adr/0032-plain-language-item-instructions.md).
