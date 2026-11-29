# Trace macOS design system

**Status:** Current product direction, grounded in the shipped SwiftUI app and owner review, 28 November 2026.
**Scope:** Main window, Insights, project details, setup, Settings, sheets, menus, and system states.
**Product source:** [PRD](docs/prd.md). Historical decisions remain in [ADRs](docs/adr/README.md).

## Product identity

Trace is a focused Mac companion for understanding session outcomes and project-specific resource instructions. Its UI should make evidence easy to scan and project actions easy to reach. It should feel native to macOS, use color to separate interaction from outcome, and avoid dashboard conventions that add reading without adding meaning.

Insights is the first view. This is deliberate and follows the PRD. It summarizes recorded gains. A project destination exposes the current Item / Actions and project controls. `tracectl` remains the source of truth; the app presents its data and invokes existing operations without taking over cleanup decisions.

## Audit findings and direction

The current app is a SwiftUI `NavigationSplitView` with an Insights-first sidebar, a destination for each configured project, native Settings, project Item / Actions, ignored items, activity and error states. First launch opens directly to Insights. The project `+` action chooses a folder and installs detected supported host integrations and project wiring in one step. An empty project detail presents a copyable first-run command. The Release app and accessibility tree were inspected after this change.

Highest-impact friction found:

- Insights controls repeated values because the former selector presentation exposed both a chosen label and a second value control. Use one compact menu per filter, with one selected value each.
- Insights cards stretched to consume the unused viewport height. Keep the two-column responsive grid, but size cards from their content with a consistent minimum. Do not expand a sparse page into giant empty panels.
- Project identity appeared in the native title, a large in-page heading, and the list container. Keep the native window title as the one project name.
- A full path and long cleanup-mode explanation occupied the primary project surface. Move path, configured agents, and mode details behind a named info button; leave the safety explanation at the exact confirmation where it matters.
- Item / Actions rows were wrapped in a large enclosing card. Use the existing row content on the canvas with quiet separators and consistent leading/trailing columns.
- The previous four-step setup and agent-selection sheet interrupted the simple add-project flow. Keep host setup automatic and show the agent-native first-run command only when the selected project has no guidance yet.

The refinement removes repeated labels and containers while preserving the sidebar, hierarchy, and established actions. The owner has since asked to replace the earlier Dr Doom green theme because it felt dull. The new color direction is recorded in [ADR-0092](docs/adr/0092-ink-and-signal-color-system.md).

## Design principles

1. **Say each fact once.** The native title carries project identity. A filter has one selected value. A metric has one number, unit, and at most one supporting line.
2. **Let content set height.** Avoid filling the viewport with tall cards when the data is sparse. Use the window width efficiently and let scrolling handle additional outcomes.
3. **Keep controls close to their object.** Project administration stays in its project menu; item actions stay on their row; detail belongs in an info popover or sheet.
4. **Use containers only when they group independent content.** Prefer alignment and subtle separators for a single project list. Avoid nesting a list inside a decorative card.
5. **Protect decisions at the point of action.** Keep explicit confirmation and the relevant safety/preservation facts in the confirmation dialog. Remove general policy narration from the browsing surface.
6. **Preserve the product's evidence contract.** Exact values keep units and scope. Moved-to-Trash bytes never imply reclaimed disk space. Missing and partial readings are not gains.
7. **Use macOS interaction patterns.** Keep the native window, sidebar, menu bar Settings, menus, keyboard shortcuts, sheets and confirmations.
8. **Make every action accessible.** Icon-only controls need a clear accessible name. Focus follows reading order, selection is not color-only, and Reduce Motion is respected.

## Visual language

### Color

Use existing dynamic Trace tokens in `app/Trace/Theme.swift`. Do not introduce a parallel palette. The updated direction is **Ink and Signal**: cool paper and ink surfaces carry dense evidence; cobalt blue marks interaction; cool teal, amber, and coral keep distinct outcome meanings. The blue is deliberately more vivid than the previous emerald accent, while status colors remain confined to actual status and outcome data.

| Role | Light | Dark |
| --- | --- | --- |
| Canvas | `#F3F5FA` | `#11141C` |
| Sidebar | `#EBEFF7` | `#151A25` |
| Surface | `#FFFFFF` | `#1B202B` |
| Elevated/control | `#E8ECF4` | `#252B39` |
| Primary text | `#151A26` | `#F4F6FB` |
| Secondary text | `#566074` | `#ADB6C7` |
| Divider | `#D9DFEA` | `#323A49` |
| Cobalt interaction/selection | `#4259C4` | `#8FA3FF` |
| Focus ring | `#334EBB` | `#AAB8FF` |
| Text/icon on cobalt | `#FFFFFF` | `#141A2C` |
| Verified positive (cool teal) | `#087C83` | `#55C6C9` |
| Review needed | `#9C650E` | `#F0B958` |
| Critical | `#B43B47` | `#FF777B` |
| Cache category | `#A36B13` | `#EDB451` |
| Build category | `#315EB0` | `#82A9FF` |
| Worktree category | `#7452BA` | `#B29CF2` |
| Container category | `#14758A` | `#67BFD2` |
| Model category | `#596479` | `#A8B2C4` |

Use cobalt only for interactive and selected states. Cool teal means a verified positive outcome, amber means review, and coral means critical. Resource-category colors identify a category and are not a health score. Pair every semantic color with a text label, glyph, or accessible value. Surfaces stay neutral and mostly opaque. Do not add a glow or decorative gradient.

Token contrast acceptance (sRGB relative luminance, rounded) is checked against the intended base surface:

| Pair | Light ratio | Dark ratio |
| --- | ---: | ---: |
| Primary text / canvas | 15.9:1 | 17.0:1 |
| Secondary text / canvas | 5.8:1 | 9.0:1 |
| Cobalt / canvas | 5.6:1 | 7.8:1 |
| On-cobalt text / cobalt | 6.1:1 | 7.3:1 |
| Positive / surface | 5.0:1 | 8.0:1 |
| Review / surface | 4.9:1 | 9.2:1 |
| Critical / surface | 5.7:1 | 6.4:1 |

These are token-level calculations, not a claim of rendered compliance. Verify actual text, symbols, controls, selected states, and Increase Contrast in both appearances. Never rely on color alone.

### Type and numbers

Use the system San Francisco family. Use SF Mono for paths and exact identifiers only. Use tabular digits for counts and measurements.

| Role | Current scale | Use |
| --- | --- | --- |
| Main metric | 36 pt semibold | One key number inside an outcome card |
| Screen title | 20 pt semibold | Native title context or a screen title, not both |
| Section / row title | 15 pt semibold | Group and item names |
| Body | 13 pt regular or medium | Essential content and controls |
| Supporting | 12 pt | Secondary factual details |
| Compact control | 11 pt medium | Short filter labels; retain system scaling/accessibility |

Do not repeat a screen title in the content. Avoid tiny all-caps eyebrows and instructional copy that narrates an obvious control.

### Spacing, shape, and density

Use the existing 4 pt rhythm: 4, 8, 12, 16, 24, 32. Existing 2, 6, 10, and 14 pt values are acceptable inside controls where they align the content. Window padding is 24 pt. Keep control hit targets usable and do not shrink them to gain density.

Use 8 pt control and panel corners, 12 pt bounded surfaces, and capsules only for compact filters/pills. Use hairline dividers for long row groups. Avoid nested containers, repeated outlines, heavy shadows, gradient borders, and card heights derived from spare viewport height.

### Icons and motion

Use SF Symbols to identify navigation, resource categories, or actions. The icon should add meaning beyond the adjacent label. Avoid a decorative icon beside every metric when it only repeats the title. Icon-only buttons need VoiceOver names and standard hover/focus affordances.

Motion should clarify disclosure, selection, or progress. Respect Reduce Motion. Do not animate numbers, add reveal-on-scroll effects, or use overshoot for simple state changes.

## Window and navigation

- Keep the native resizable macOS window and `NavigationSplitView`.
- Insights remains the first sidebar destination. Each tracked project is its own destination under Projects. There is no aggregate Projects overview.
- Preserve the existing Insights, project, and Settings commands. Settings opens from the app menu/standard Settings command; do not add a duplicate in-content destination.
- Allow the sidebar to collapse. Keep content usable at the current minimum window size and avoid fixed-width content that clips when resized.
- Keep the Ink and Signal palette, sidebar surface, and project icon colors consistent across both appearances. Use the matching target-level `AccentColor` asset so native selection and controls follow cobalt.

## Surface patterns

### Insights

- Answers: what positive session outcomes were reliably recorded?
- One compact row contains Project, Period, and Agent menus. Each menu shows one value; do not pair it with a duplicate picker.
- `tracectl status --json` exposes a composed `insights` block (KPIs, baseline ring inputs, agent breakdown, recent outcomes). The app reads that payload for the unfiltered All-time view and recomposes locally when filters narrow the set.
- The page shows a horizontal KPI strip (Back to Baseline, Conditions in Range, Workloads Stopped, Moved to Trash when each gain exists), a Mac Idle Baseline ring with agent session bars, and a Recent Session Outcomes table (Project, Agent, Outcome, Impact, When).
- KPI and panel height follow content. No helper paragraphs, persistent refresh spinner, or filler to occupy unused space. Keep the distinction between moved-to-Trash bytes and freed disk space in the accessible description/help.
- Empty states say what is missing once. Errors state the issue and offer the existing retry.

### Project detail

- The native window title is the project's single visible identity in the main window.
- Put the info control beside the project controls. Its popover contains the full path, configured agents, current mode, and mode explanation.
- Present Item / Actions directly on the canvas. Use quiet separators, aligned icon/name/action columns, and existing row controls. Do not wrap the whole list in a large card.
- Keep project mode, ignored-item restore, and unconfigure in the project menu. Keep consequential mode changes and unconfiguration behind existing confirmations.
- Keep full Item / Actions text and row operations available. Reduce surrounding narration, not the user-authored instruction.

### Project onboarding and Settings

- Open directly to Insights and the project list. The sidebar `+` opens the native folder picker; adding a project automatically installs detected supported host integrations and project wiring.
- Select the added project and show a copyable first-run command only while it has no Item / Actions guidance. In Codex, show `$trace setup`; `/trace` opens the slash-command picker.
- Keep setup failures visible with a direct retry. Do not add an agent-selection wizard or separate project-configuration sheet to the add flow.
- Settings remains grouped by Appearance, Agents & Skills, Projects & Scope, Unconfigured Projects, Guardrails, and Privacy. Keep visible field labels and staged Apply behavior where it exists.
- Item-memory editing keeps scope, the editable memory, save/cancel, busy/cancel, error, usage, and saved state. Do not remove necessary status or safety text.
- Ignored-items keeps the restore operation, an empty state, and loading/error feedback.

## Accessibility and acceptance

- Verify light and dark appearance, compact/default/wide window sizes, and increased contrast where supported.
- Verify keyboard navigation, menu shortcuts, default/cancel behavior in dialogs, and focus return after sheets/popovers.
- Verify VoiceOver names/values for filters, project info, project menu, Item / Actions controls, and card values.
- Respect Reduce Motion and Reduce Transparency.
- Compare screenshots of the actual running app with this system after every major change. Build success alone is not visual acceptance.

## Audit scope limits

The rebuilt Release app was inspected in Insights and a selected project's empty state. The project sidebar, agent list, copyable `$trace setup` command, and Resource Inspector were visible. Settings was also inspected through its accessibility tree; secondary memory and ignored-item sheets still require runtime acceptance.

## References

- [Apple Human Interface Guidelines: Sidebars](https://developer.apple.com/design/human-interface-guidelines/sidebars)
- [Apple Human Interface Guidelines: Toolbars](https://developer.apple.com/design/human-interface-guidelines/toolbars)
- [Unslop UI skill](https://github.com/felipebasurto/unslop-ui)
- [Insights decision, ADR-0090](docs/adr/0090-insights-outcome-cards.md)
- [Project detail decision, ADR-0091](docs/adr/0091-compact-project-detail.md)
