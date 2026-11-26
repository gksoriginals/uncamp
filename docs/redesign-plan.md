# Trace UI refinement plan

**Status:** Audit complete; restrained cleanup in progress.
**Design authority:** [DESIGN.md](../DESIGN.md). Product behavior remains in the [PRD](prd.md).

## Scope and constraints

Improve scan speed, screen density, and directness without changing Trace's current color identity, sidebar, main workflows, or business logic. Preserve `tracectl` as the source of truth and keep every current operation and safety confirmation. Changes should remove repetition and unnecessary surfaces before adding controls.

## Audit summary

- **Insights:** duplicate filter value controls created avoidable clicks and visual repetition; cards grew to fill the viewport even with little data; empty/error states and the gains-only data contract exist.
- **Project detail:** the project name repeated in window title, heading, and card; the local path and lengthy mode explanation were always visible; the Item / Actions list sat in one oversized card even though it is already a single surface.
- **Shared chrome:** the automatic refresh spinner was visible in the toolbar even when it added little context. It is removed; refresh remains automatic and failures retain retry.
- **Settings:** native Settings scene is present, with appearance, agents/skills, project scope/discovery, guardrails, and privacy. Runtime accessibility inspection found the controls; screenshots of that window were not reliable in this environment.
- **Setup and secondary sheets:** source review confirms four-step setup, configuration, memory editing, and ignored-item restoration. Their non-default states need live inspection when safe representative data is available.
- **Responsive/accessibility coverage:** keyboard and VoiceOver structure exists on many controls, but compact, wide, light/dark, and full keyboard-only paths remain acceptance work rather than proven facts.

## Prioritized work

### P0: Remove repeated information and dead space

- Keep Insights first and retain the three filters in one compact row, with one selected value per menu.
- Let outcome cards use content-led heights and a consistent minimum, not the leftover viewport height. Preserve the two-column grid and narrow-window reflow.
- Keep the project name in the native window title only. Move path, agents, and mode explanation into an info popover.
- Remove the outer project-list card and align rows with consistent insets and quiet dividers.
- Retain the project menu and every Item / Actions operation.
- Keep the exact safety explanation in the confirmation dialog where cleanup mode changes.

### P1: Validate interaction and resilience states

- Exercise project filter multi-selection, period, and agent menus. Confirm selection feedback and one-click access to each menu.
- Exercise project info, mode menu, ignored-item sheet, detailed-memory editor, and item actions.
- Inspect loading, no-results, error/retry, and no-items states from representative fixtures or a safe test account.
- Test keyboard access, VoiceOver names/values, Return/Escape behavior, and focus return.

### P2: Complete responsive and appearance checks

- Capture the actual app at minimum, default, wide, and full-screen sizes.
- Verify light and dark mode, increased contrast, Reduce Motion, and Reduce Transparency.
- Check filters and project controls at narrow widths, with menus and popovers open.
- Adjust shared spacing tokens or component insets only where screenshots show an alignment or density problem.

### P3: Audit the remaining app surfaces

- Review setup steps, project configuration, Settings, ignored items, and item-memory editing at runtime when a representative state is safely available.
- Shorten helper copy only when it repeats a control or states information available at the point of action. Keep visible labels, safety explanations, constraints, and recovery instructions.
- Align menu labels and shortcuts with the existing Insights-first, project-per-destination structure.

## Interaction inventory

| Surface | Preserve | Friction to address |
| --- | --- | --- |
| Main window | Insights first, sidebar, per-project destinations, Settings menu | Keep selection accent/surface consistent; preserve collapse and resize |
| Insights | Project, period, agent filtering; positive evidence; retry | One control per filter; content-led cards; concise empty state |
| Project detail | Mode, ignored list, unconfigure, Item / Actions | One project title; info popover; flat rows and aligned actions |
| Item / Actions | Detailed memory, ignore, restore, cancellation | Keep long user-authored actions readable; reduce wrapper chrome |
| Setup | Four steps, discovery, guardrails, save/recovery | Compact progress and only decision-relevant instructions |
| Settings | Appearance, agent skills, project scope, privacy | Keep grouped native form; trim repeated helper copy |
| Configure project | Agent detection/selection and configuration | Clear selected vs detected state, validation and failure recovery |
| Sheets/dialogs | Confirmations and edits | Native sizing, default/cancel keys, focus return, concise scoped text |

## Verification gate

For each major change: build the app, launch that exact build, inspect its screenshot and accessibility tree, exercise affected controls, and compare against [DESIGN.md](../DESIGN.md). Record Pass, Fail, or Unverified for both appearances, representative sizes, and keyboard/accessibility checks. Do not treat a build as visual acceptance. Do not introduce tests unless requested; use existing build and acceptance checks.
