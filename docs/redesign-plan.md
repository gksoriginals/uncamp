# Trace macOS Redesign Plan

**Status:** Implemented; verified surfaces and remaining runtime limits are recorded below.
**Design authority:** `DESIGN.md` and the product contract in `docs/prd.md`.

## Constraints

- Preserve current product behavior and `tracectl` contracts. Swift remains the presentation layer; do not add resource judgments, filesystem scans, CLI command execution outside the current client, or cleanup enactment to the app.
- Insights opens first. Projects retains current project cards/actions and linked memory workflows.
- Keep safety invariants: record-only cannot clean, session-owned workloads follow the project lifecycle, disk cleanup requires consent and remains agent/tool-owned, and unconfigure preserves memory.
- Use existing models and operations unless a specific behavioral gap is approved. Update `docs/prd.md` only if the approved design changes product behavior.
- Build, launch, inspect screenshots, and exercise relevant interactions for each major implementation slice. Do not treat source checks or a build as runtime acceptance.

## Current architecture and surface map

- `TraceApp` / `RootView` / `AppChrome`: app lifecycle, first-run routing, custom title-bar shell, navigation, settings overlay, and periodic refresh.
- `HomeView.swift`: Insights charts and filters; Projects list, project mode and administration menus, Item / Actions rows, ignored-items sheet, and agent activity banner.
- `SetupView`: four-step first-run setup for agents/skills, roots, guardrails, and saving.
- `SettingsView`: appearance, agent skills/auth status, project roots/opt-outs/discovery, guardrails, privacy, and staged Apply.
- `ConfigureProjectModal`: detected project and selected-agent setup confirmation.
- `ItemMemoryView`: agent-assisted detailed memory editing, with loading, cancellation, error, usage, and saved states.
- `TraceStore`, `TraceCLIClient`, `AppModel`, and `SessionSupervisor`: local contract decoding, CLI requests, presentation state, and agent-run lifecycle. Preserve this boundary.

## Prioritized implementation sequence

### P0 — Lock the shell and shared language

- Align menu labels and setup copy with Insights / Projects; remove stale Home naming.
- Replace the floating custom chrome with a standard macOS window title bar and focused toolbar.
- Route Settings through the native app menu and standard shortcut; do not duplicate it with a toolbar gear.
- Establish semantic colors, type, spacing, status labels, focus treatment, and basic form/row/chart components from `DESIGN.md`.
- Preserve automatic refresh, error banners, and active-agent status.

### P1 — Make Insights legible and trustworthy

- Keep Insights first and make reliable, partial, missing, and unscored counts visible before charts.
- Group the four scored baseline readings as the primary analysis. Keep setup cues and other Trace outcomes separate below.
- Rework chart density and responsive columns for narrow, default, wide, and full-screen layouts.
- Add accessible summaries and exact-value alternatives for every chart; preserve units, lower-bound status, and scoreability.
- Retain project, period, agent, and outcome filters and make their selected state easy to scan.
- Design honest empty, no-match, partial-data, and load-error states with useful next actions.

### P2 — Reshape Projects without dropping actions

- Remove the aggregate Projects overview destination. Use one project row per tracked project in the sidebar, each opening that project's detail.
- Bring project mode, configured agents, and current Item / Actions into the detail hierarchy.
- Preserve project sorting, category preview, row expansion semantics, ignored-item restoration, memory review, activity, and unconfigure.
- Keep consequential changes behind native confirmations; retain explanatory safety and preservation text.
- Design no-project, no-items, no-session, and project-discovery states.

### P3 — Make setup and configuration cohesive

- Rebuild the four-stage setup with compact progress, direct step titles, a consistent footer, and keyboard behavior.
- Preserve agent detection, skill selection, project root discovery, opt-outs, never-touch paths, provider-boundary copy, and save failure recovery.
- Rework per-project configuration as a native sheet/window with clear detected versus selected agents and an unavailable/empty state.
- Keep unconfigured and dismissed discoveries reachable in Settings and preserve dismiss/configure/restore operations.

### P4 — Refine Settings and memory workflows

- Group native Settings into focused, scannable sections while retaining staged Apply and immediate appearance changes.
- Clarify agent readiness states (ready, unknown, unsupported, terms unmet) with text and recovery steps.
- Refine the Item / Actions memory editor: scope, current instruction, empty/unchanged state, busy/cancel, error, usage, and saved confirmation.
- Retain ignored-item loading, empty, restore, and Done states; ensure selection and focus behavior is native.

### P5 — App-wide polish and acceptance

- Add and verify menu commands and shortcuts for Insights, individual projects, Settings, and active run controls.
- Audit every context menu, destructive confirmation, prompt, sheet, and error path with VoiceOver and keyboard-only navigation.
- Verify light, dark, system, increased contrast, Reduce Motion, and larger text.
- Capture runtime screenshots at minimum, default, wide, and full-screen sizes; compare against `DESIGN.md` and refine.
- Check existing acceptance behavior for current workflows without replacing business logic or rewriting test expectations to suit the UI.

## Interaction inventory for implementation

| Area | Existing action to preserve | Redesign focus |
|---|---|---|
| Main window | Switch Insights / project; periodic refresh; open Settings | Native toolbar/sidebar, clear selected state, compact layout |
| Insights | Filter by project, period, agent, outcome; inspect session metrics | Data hierarchy, exact values, chart alternatives, empty/error states |
| Projects | Open project, expand items, change mode, inspect ignored items, unconfigure | One direct sidebar destination per project, context menus, safety explanations |
| Item / Actions | Read detail, ask agent to revise, ignore, restore | Clear separation of read/review actions; keyboard and focus access |
| Setup | Four steps, folder picker, redetect agents, save | Progress, direct copy, validation, load/error/retry states |
| Settings | Change appearance, roots, agent skills, guardrails; Apply | Native Settings window, grouped sections, staged-change clarity |
| Configure project | Choose agents and configure | Selected/detected distinction, no-agent validation, progress/failure |
| Agent activity | Allow once, reject, stop; show status/error | Persistent status placement, accessible actions, clear permission language |
| Window | Resize, minimize, zoom, full-screen | Sidebar collapse, chart reflow, no clipped controls, useful minimum size |
| Menu bar | Open sections/settings; stop active agent | Accurate labels, standard shortcuts, active-state commands |

## Verification gate per major slice

1. Build the app using the documented Xcode project/scheme.
2. Launch the actual built application and inspect its accessibility tree and screenshots.
3. Exercise the actions changed in that slice, including keyboard and VoiceOver paths where applicable.
4. Compare the result with `DESIGN.md`, at representative sizes and in light/dark appearance.
5. Record each acceptance criterion as Pass, Fail, or Unverified with observed evidence. Fix failures before moving to the next slice.

## Implementation status

- **P0 shell:** implemented: standard title bar, native Settings scene and app-menu shortcut, Insights first, direct project sidebar destinations, keyboard navigation commands, and the Trace-matched sidebar surface/accent. The owner screenshot prompted a near-canvas green-neutral sidebar, emerald app accent, and emerald project-symbol tint. Release build and launch passed; the accessibility tree confirms Insights-first navigation. The capture was too small for a reliable visual comparison, so exact color rendering is unverified.
- **P1 Insights:** implemented: baseline status counts, baseline-first hierarchy, exact readings disclosure, explicit no-match state, accessible chart labels, and latest readings beneath metric charts. Runtime chart, period filter, Insights shortcut, light/dark appearance, and zoom interactions verified.
- **P2 Projects:** implemented: no Projects overview destination; each project opens its own details while retaining Item / Actions and existing project operations. Live project detail and memory/ignored-item sheets inspected. Ignore and unconfigure confirmation prompts were opened then canceled; no data was changed.
- **P3 setup/configuration:** configuration is a native sheet with explicit agent selection and inline failure state; setup actions use the shared primary button. Setup and successful configuration could not be exercised at runtime because setup is complete and discovery found no candidates.
- **P4 Settings/memory:** Settings is a native scene opened from the app menu (`⌘,`) without a duplicate toolbar gear. Appearance was reviewed in light/dark and restored to System. Item memory and ignored-item sheets were opened and dismissed. Detailed error/busy/save flows remain runtime unverified.
- **P5 acceptance:** Debug build and `python3 scripts/check-app.py` passed for the redesign; the later sidebar accent/surface refinement also passed a Release build and launched from `/Applications/Trace.app`. The accessibility tree confirms that Insights and the project rows remain available. `git diff --check` passed. Zoom in/out was verified; minimum/narrow and full-screen layouts, VoiceOver, keyboard-only traversal, increased contrast, and larger text remain unverified. The post-refinement CUA screenshot was too small for a reliable color comparison, and CUA window resizing was unavailable. Current setup state prevents first-run configuration acceptance. No claim is made for those paths.
