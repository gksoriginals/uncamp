# Insights and project detail

Use the current **Ink and Signal** palette documented in [DESIGN.md](../../../../DESIGN.md) and [ADR-0092](../../../../docs/adr/0092-ink-and-signal-color-system.md): cool-neutral light/dark surfaces, cobalt interaction, cool teal for positive outcomes, amber for review, and coral for critical states. Do not restore the former emerald accent as the brand color.

**Owner direction:** Insights remains the initial destination because that is the PRD decision. Keep Trace's existing colors and familiar native sidebar while reducing repeated text, unnecessary containers, and avoidable clicks.

## Insights

- Put Project, Period, and Agent in one compact filter row. Each filter is one menu with a single visible selected value. Do not pair a custom selected-value label with a second picker.
- Use the available width with a responsive two-column outcome-card grid. Size cards from their content with a consistent minimum; do not stretch them to fill unused window height.
- Keep exact values, units, and useful evidence. Retain icons only when they help identify an outcome category or control. Do not add helper text that restates a title or explains an obvious filter.
- Keep data eligibility and the Trash-versus-free-space distinction truthful and accessible.

## Project detail

- The native window title already identifies the selected project. Do not repeat that name as a large heading and again above the Item / Actions list.
- Keep the main surface focused on Item / Actions. Use aligned rows and quiet dividers rather than a large outer card around one continuous list.
- Move the full path, configured agents, and current mode explanation behind a clearly named info control.
- Keep mode, ignored-item and unconfigure actions in the existing project menu. Keep consent and preservation details in the relevant confirmation dialog. Every row action and authored instruction remains available.

**Scope limits:** These rules apply to Insights and selected-project detail only. They do not establish a redesign for setup, Settings, project configuration, or the memory and ignored-item sheets. Current code and [DESIGN.md](../../../../DESIGN.md) are the source for other surfaces.

Source review is complete for the rules above. Rendered behavior in the current Ink and Signal palette remains unverified until the release app is inspected in both light and dark appearances.

**Evidence:** owner feedback and runtime inspection in the 26 November 2026 redesign; [Insights source](../../../../app/Trace/Views/InsightsGainsView.swift), [project source](../../../../app/Trace/Views/HomeView.swift), [PRD](../../../../docs/prd.md), and [design system](../../../../DESIGN.md).
