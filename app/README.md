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
- **Trace:** equal metric tiles, a collapsed decision checklist and a visible five-outcome native table with Show more and row expansion; reads local records with no model call.
- **Ask Trace:** contextual floating memory-first Ask (`⌘K`), Send inside the composer, no global scope dropdown, explicit project choice before agent escalation.
- **Review sheet:** Reviewing → Actions → Execute with Stop, permissions, exact cleanup consent and temporary results.
- **Restore:** beside the exact journaled activity, with confirmation and no overwrite.
- **Settings:** project selection/removal/opt-outs, agents/skills, protected paths, retention and essential preferences; no Light/Dark/System switch.

No History, project-detail, raw-memory or separate queue/result/recovery destinations. Preserve the single fixed Forest / Steel glow theme and transparent window controls; no tooltips. [ADR-0015](../docs/adr/0015-unified-activity-home.md).

Focused activity contract checks:

```bash
swiftc app/Trace/Models/Models.swift app/Trace/Models/Activity.swift app/Checks/ActivityChecks.swift -o build/activity-checks
./build/activity-checks
```

Quit ends owned agent work and any optional background review. Skills still work with the app closed.

## Data

- `~/.trace/index.md`
- `<project>/.trace/memory/*.md`, `decide-later.md`, `insights.md`
- App-only: `~/Library/Application Support/Trace/`

Install skills: `../skills/install.sh --project /path/to/project`
