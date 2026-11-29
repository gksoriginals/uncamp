# Insights and project detail

Use the current **Ink and Signal** palette documented in [DESIGN.md](../../../../DESIGN.md) and [ADR-0092](../../../../docs/adr/0092-ink-and-signal-color-system.md): cool-neutral light/dark surfaces, cobalt interaction, cool teal for positive outcomes, amber for review, and coral for critical states. Do not restore the former emerald accent as the brand color.

**Owner direction:** Insights remains the initial destination because that is the PRD decision. Keep Trace's existing colors and familiar native sidebar. The Insights content follows `docs/design/trace-redesign.pen`: KPI strip, baseline ring, agent breakdown, and recent session outcomes, fed by `tracectl status` `insights`.

## Insights

- Put Project, Period, and Agent in one compact filter row. Each filter is one menu with a single visible selected value. Do not pair a custom selected-value label with a second picker.
- Prefer the CLI-composed `insights` payload for the unfiltered All-time view. When filters narrow the set, recompose locally with the same gains rules.
- Show available KPIs in a horizontal strip (Back to Baseline, Conditions in Range, Workloads Stopped, Moved to Trash). Pair with Mac Idle Baseline, sessions-by-agent bars, and a Recent Session Outcomes table (Project, Agent, Outcome, Impact, When).
- Keep exact values, units, and useful evidence. Keep the Trash-versus-free-space distinction truthful and accessible. No persistent refresh spinner or helper paragraphs that restate controls.

## Project detail and first-run setup

- The native window title already identifies the selected project. Do not repeat that name as a large heading and again above the Item / Actions list.
- Keep the main surface focused on Item / Actions. Use a compact, themed list with Resource, Category, and Decided Action columns; put the resource path below its name and open the full instruction in the inspector when a row is selected. Do not add row-level Edit/Delete actions.
- Move the full path, configured agents, and current mode explanation behind a clearly named info control.
- Keep mode, ignored-item and unconfigure actions in the existing project menu. Keep consent and preservation details in the relevant confirmation dialog. Every row action and authored instruction remains available.
- Keep a first-run state inside the normal project detail. Show a copyable setup command for the selected host, and explain that setup starts collecting guidance and session insights.
- For Codex, use `$trace setup`; `/trace` is a slash-command lookup. Do not invent a custom slash command for a skill-based integration.
- Start onboarding from the sidebar `+`: choose the folder, configure detected supported hosts automatically, and select the new project. Do not route first launch through a setup wizard or host-selection sheet.

**Scope limits:** These rules apply to Insights, selected-project detail, and project onboarding only. They do not establish a redesign for Settings or the memory and ignored-item sheets. Current code and [DESIGN.md](../../../../DESIGN.md) are the source for other surfaces.

**Evidence:** owner request to implement `docs/design/trace-redesign.pen` Insights while preserving Ink and Signal and native sidebar; [Insights source](../../../../app/Trace/Views/InsightsGainsView.swift), [CLI insights composer](../../../../cli/trace_runtime/insights.py), [PRD](../../../../docs/prd.md), and [design system](../../../../DESIGN.md).
