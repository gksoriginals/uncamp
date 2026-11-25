# Trace macOS Design Direction

**Status:** Approved and implemented; acceptance gaps are listed in `docs/redesign-plan.md`
**Scope:** Native macOS app shell and all current app surfaces
**Product direction:** Insights is the first view. Projects remains the operational surface. `tracectl` remains the source of truth.

## Product identity

Trace should feel like a quiet instrument for understanding whether coding work left the Mac at its idle baseline. Its confidence comes from clear evidence, careful language, and predictable macOS behavior. It is not a system monitor, a cleaner, or a dashboard that invents certainty from incomplete readings.

The interface should make three things easy to answer:

1. What happened across recent sessions?
2. Which readings are reliable, partial, missing, or outside tolerance?
3. What project instructions and recorded actions explain the result?

The app presents local CLI data and launches an agent when the user asks for a review. It does not independently decide whether resources are obsolete or enact cleanup.

### Owner-directed sidebar refinement — 2026-11-26

The owner's screenshot showed the native sidebar using the system's bright blue selection and icon tint against a charcoal surface that stood apart from Trace's near-black content canvas. Keep the native `NavigationSplitView` and its list selection, but make the sidebar feel continuous with Trace: use a green-neutral surface (`#F1F4F2` light, `#111512` dark), the app's emerald `AccentColor`, and emerald list-symbol tint. This keeps selected navigation legible while removing the unrelated blue accent and the large gray surface shift. The Release build succeeded and launched with the Insights-first accessibility tree intact. The computer-use screenshot was too small for a reliable color-by-color comparison, so visual color acceptance remains unverified.

## Audit snapshot

The existing app is a native SwiftUI macOS app with an Insights-first main window, a Projects view, an Appearance and project Settings surface, a four-step first-run setup, project configuration confirmation, ignored-items sheet, and item-memory editor. The Xcode Debug build succeeded and the checkout-built app launched on macOS. Runtime inspection covered Insights, the Projects list and expanded project details, Settings, the item-memory sheet, and the period filter. Setup and project-configuration states were reviewed in source because the installed app has already completed setup and has no unconfigured project candidate.

The checkout and installed app both showed Insights first, consistent with the PRD and the owner's correction. `app/README.md` still describes the older Home-first model, so the PRD is the design authority for this work.

### Findings

- **Insights has a clear contract but a long scan.** It leads with combined per-session baseline status and the four scored readings, then continues into setup, workload, Trash, footprint, and token charts. The current equal-weight chart grid makes the most important status compete with secondary outcomes and requires substantial scrolling.
- **Evidence states need stronger hierarchy.** Partial, missing, and unscored values exist in the model, but the first screen should make them as visible as success and failure. Chart labels alone do not give VoiceOver users equivalent access to chart values.
- **Projects combines several jobs in one card.** A project row expands into Item / Actions, while a separate menu holds mode, ignored items, and unconfigure. The hierarchy, current mode, and one next action should be easier to scan without weakening consent or safety explanations.
- **Settings has competing window patterns.** The app declares a native `Settings` scene, but the visible gear and menu route to a custom centered overlay. Settings also contains appearance, agent skills, project roots, discoveries, guardrails, and privacy in one long grouped form.
- **Navigation labels drift.** The current top-level control is Insights / Projects, while the app menu still says Home. Setup copy also says project discovery launches on Home.
- **The visual system has more decoration than the data needs.** Custom hidden-title-bar chrome, floating controls, gradient green card strokes, glows, and a custom button style appear across the app. Status and measurement content would benefit from flatter surfaces, a single restrained accent, and more deliberate grouping.
- **The current window is usable but has not been tested across sizes.** The source sets a 920 × 700 default and a 720 × 560 minimum. The audit did not verify small-window, full-screen, light-mode, or dark-mode layouts.
- **Keyboard behavior is thin.** The main app menu offers Home, Settings, and Stop agent but no declared shortcuts for switching the two main sections. A keyboard-only walkthrough was not completed.
- **Loading and failure states exist in code.** Refresh, agent activity, ignored-items loading, status banners, and save errors are present, but their visual and interaction behavior still needs a systematic runtime pass.

## Design principles

1. **Evidence before interpretation.** Label outcomes using the product's actual scored contract. Never turn partial or missing readings into passes or zeroes.
2. **One clear primary question per view.** Insights answers “how did sessions affect baseline?” Projects answers “what does this project know and what can I do next?”
3. **Keep safety visible at the decision.** State who acts, what is affected, and what is preserved beside changes to project mode, ignored items, and unconfiguration.
4. **Use native Mac behavior.** Prefer the standard title bar, toolbar, sidebar/list/detail navigation, Settings window, menu bar commands, and sheets for bounded detail.
5. **Show useful detail without stacking containers.** Use whitespace, alignment, rules, and restrained surface changes to organize content. Reserve bordered groups for content that benefits from separation.
6. **Preserve the CLI boundary.** SwiftUI formats and navigates data; `tracectl` owns project reads and changes. A redesign must not move business decisions or cleanup authority into the app.
7. **Motion explains state.** Use short selection, disclosure, and progress transitions. Respect Reduce Motion and keep every state change understandable without animation.

## Visual system

### Typography

- Use the system San Francisco family for interface text and headings.
- Use SF Mono only for paths, identifiers, and exact measurements where fixed-width digits improve comparison.
- Keep headings compact: page title about 20 pt, section title 15–16 pt, body 13–14 pt, supporting text 11–12 pt. Use a larger numeric style only for a small number of key baseline summaries.
- Prefer system text styles or scalable equivalents so Larger Text and accessibility settings remain usable.
- Use tabular digits for counts and measurements; show units and measurement scope in text.

### Semantic color

Use system-adaptive canvas, primary/secondary labels, and separators. Keep Trace's existing emerald green as the brand accent; the approved decision is to refine its use, not replace the identity. Apply it sparingly to selected navigation, primary actions, focus, and the positive “within tolerance” state. Reserve amber for partial/review, red for explicit errors or out-of-tolerance state, and secondary gray for missing, unscored, or neutral information. Pair every status color with a word or symbol. Avoid gradient status scales, colored card borders, ambient glow, and color-only distinctions.

The sidebar uses a near-canvas green-neutral surface (`#F1F4F2` light, `#111512` dark), the target-level `AccentColor` asset uses Trace emerald for native selection and controls, and `listItemTint` keeps project/navigation symbols in the same emerald instead of the system-blue default.

### Spacing and density

Use a 4 pt base rhythm: 4 pt for related inline items, 8 pt within controls, 12–16 pt between related groups, and 24 pt between major sections. Keep chart axes, labels, and data legible at the minimum window size. Prefer more useful values in a stable list or accessible table over adding more chart tiles.

### Iconography

Use SF Symbols for navigation, disclosure, settings, state, and standard actions. Keep resource-category marks secondary to names. Do not rely on decorative logos or custom glyphs to carry meaning that should be in text.

## Component anatomy

- **Window shell:** standard resizable titled window with native traffic lights and a toolbar. The toolbar contains primary navigation context, relevant filters/actions, and a predictable Settings command.
- **Navigation:** a macOS sidebar on the green-neutral near-canvas surface, with emerald selected-state accent and project symbols. Include Insights and one selectable destination per tracked project; collapse it at compact widths. Each project row opens that project's detail so selected project context persists and long Item / Actions content has room. Do not add a separate Projects overview destination.
- **Insight summary:** a concise baseline summary with reliable completed counts and explicit partial/missing counts, followed by the combined per-session status visualization.
- **Metric section:** four scored baseline metrics grouped together with comparable scales and visible units. Provide a compact data-list/table equivalent for every chart.
- **Secondary outcomes:** setup cues, workloads, Trash, outside-project footprint, and token exposure remain visible lower in Insights, grouped by meaning and clearly separated from scored baseline status.
- **Project detail:** project name, mode and configured agents first; Item / Actions rows below; recent session/activity context where the existing model provides it. Keep row actions close to their row and less frequent project administration in a context menu.
- **Settings:** use the native Settings window with focused groups for Appearance, Agents & Skills, Projects & Scope, Guardrails, and Privacy. Preserve the existing staged Apply behavior for preference changes and distinguish it from immediate appearance changes.
- **First-run setup:** a focused setup window with a clear step title, short progress indicator, one primary task per step, and persistent Back / Continue actions. Keep the four existing stages and their semantics.
- **State components:** use consistent inline loading, empty, error, and success patterns. Errors explain recovery and preserve diagnostic text selection.

## Interaction and window behavior

- Use selection and disclosure for navigation and detail; use a sheet for bounded editors and ignored-item management. Settings stays in the standard app menu and does not need a duplicate toolbar gear.
- Use native confirmation dialogs when an action changes project wiring, enables cleanup, or suppresses a resource. Explain the consequences in direct, compact language.
- Keep resource cleanup decisions and disk operations outside the app; show recorded actions as history and hand off agent-led review only on explicit request.
- Add menu-bar commands for Insights, Projects, Settings, and any active-run controls. Provide standard shortcuts for section switching and Settings, and keep Escape/Return behavior scoped to the active sheet or dialog.
- Keep critical actions reachable when windows shrink. Let the sidebar collapse before chart labels or project details become cramped. Support full-screen and standard window resizing.
- Keep animation brief and state-led. Honor Reduce Motion. Do not use glass as a default surface treatment.

## Accessibility requirements

- Every control has a meaningful VoiceOver label, role, value, and hint where needed; keyboard focus order follows visual reading order.
- Every chart has a text summary and accessible rows with exact values, units, reliability, and before/after context.
- Partial, missing, and unscored states are distinguishable without color and are never announced as successful baseline outcomes.
- Support full keyboard navigation, visible focus, standard menu shortcuts, and non-pointer access to context actions.
- Respect system appearance, increased contrast, Reduce Motion, and text-size/accessibility settings. Avoid clipping paths and labels at compact widths.
- Maintain readable contrast for body text and status labels in light and dark appearances.

## Platform references

- [Apple HIG: Designing for macOS](https://developer.apple.com/design/human-interface-guidelines/designing-for-macos)
- [Apple HIG: Sidebars](https://developer.apple.com/design/human-interface-guidelines/sidebars)
- [Apple HIG: Toolbars](https://developer.apple.com/design/human-interface-guidelines/toolbars)
- [Apple HIG: The menu bar](https://developer.apple.com/design/human-interface-guidelines/the-menu-bar)
- [Apple HIG: Windows](https://developer.apple.com/design/human-interface-guidelines/windows)
- [Apple HIG: Settings](https://developer.apple.com/design/human-interface-guidelines/settings)

## Approved decisions

- Insights remains the first view, as required by `docs/prd.md` and confirmed by the owner.
- Keep the existing emerald brand color. Use it in selected/primary/positive states and use amber, red, and gray for partial/review, critical/off-tolerance, and missing/unscored states.
- Use the native sidebar plus project list/detail navigation.
- Remove the Projects overview row. Keep Insights as the only aggregate destination and show each tracked project directly under a “Projects” sidebar section.
- Keep the system `NavigationSplitView` selection behavior while matching the sidebar surface and accent to Trace; do not rely on the host's unrelated blue accent for Trace navigation.
- Keep the combined baseline status visualization and add a concise count summary and exact-reading disclosure for keyboard, VoiceOver, and precise inspection.
