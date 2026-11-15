# ADR-0036: Centered Modal Settings Window, Sonar Scope Icon, and Clean Window Chrome

- **Status:** accepted
- **Date:** 2026-11-15
- **Deciders:** Gopi, Antigravity
- **Supersedes:** ADR-0021's top-left brand mark and logo in window chrome; ADR-0023's popover-based settings presentation

## Context

Following the implementation of the developer-neutral Light and Dark mode theme (ADR-0035) and In-App Project Discovery (ADR-0034), dogfooding highlighted key areas requiring refinement:
1. **Settings Dialog**: The gear button opened a small anchored popover with a dialogue callout arrow. For a macOS developer tool, settings should present as a dedicated centered modal window.
2. **Notification Bell Badge**: The decision bell retained a persistent count badge even when all decisions had been reviewed or cleared, because the count had been coupled with discovered candidate projects.
3. **Window Chrome Clutter**: Redundant "Trace" text and app logo in the top title bar took up space next to native macOS traffic lights.
4. **Dock Refresh Action**: The bottom dock had an explicit "Scan for projects" text label and container box that added visual clutter.
5. **App Icon Clarity**: The previous divider/caliper logo accidentally resembled a letter "A" and was ambiguous. The user requested a single simple item adhering to Emil Kowalski design principles.
6. **Project Discovery List**: As new candidate projects were discovered on disk, they threatened to push existing active projects down the page unless collapsible.

## Decision

1. **Centered Modal Settings Window**:
   - Replaced the popover callout with a centered modal window overlay (`520 × 500 pt`) with an ambient dim backdrop (`Color.black.opacity(0.52)`).
   - Features a clean window title bar with a `"Settings"` header and an explicit `"✕"` close button with `Esc` (`.keyboardShortcut(.cancelAction)`) and backdrop tap dismissal.
   - Styled with Dr. Doom's flowing imperial emerald border gradient (`1.2pt`) and deep physical elevation shadow.

2. **Decoupled Notification Bell Badge**:
   - The notification bell displays as a bare `bell` / `bell.fill` glyph with zero container box.
   - Badge counter is strictly bound to pending/open decisions (`($0.status ?? "open") == "open" || $0.status == "planned"`). Clearing or dismissing decisions immediately drops the badge count to 0, hiding the badge.

3. **Clean Uncluttered Window Chrome**:
   - Removed the "Trace" text and logo mark from the top title bar.
   - The leading edge of the window chrome is kept clear for native macOS window traffic lights. The trailing edge cleanly hosts the notification bell and settings gear.

4. **Simplified Dock Refresh Icon**:
   - Replaced the "Scan for projects" button text and box with a simple, bare `arrow.clockwise` icon.
   - Rotates continuously with a linear animation while project scanning is active.

5. **Single-Item App Icon: Sonar / Radar Scope**:
   - Replaced the ambiguous caliper design with a single physical instrument: a **Sonar / Radar Scope** in Dr. Doom imperial emerald and dark brushed titanium.
   - Features a brushed titanium bezel with precision cardinal tick marks, deep obsidian recessed scope cavity, 3 concentric range rings, crosshair reticle axes, a luminous radial sweep beam with phosphor persistence trail, and detected cache blips.
   - Rendered across all macOS resolutions (16×16 to 1024×1024) in `AppIcon.appiconset`.

6. **Collapsible Discovered Projects**:
   - Discovered projects appear in a collapsible accordion section on Home, preventing active project cards from being buried while allowing quick batch or individual configuration.

## Consequences

- The app feels fast, native, focused, and free of redundant branding or dialogue popover arrows.
- Settings behaves as a first-class centered window without navigating away from the Home canvas.
- Notifications accurately reflect pending decisions with immediate zero-badge feedback upon review.
- All decisions are accepted and in active production. No open ADRs remain.
