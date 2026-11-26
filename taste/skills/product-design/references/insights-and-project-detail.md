# Insights and project detail

Use the current **Ink and Signal** palette documented in [DESIGN.md](../../../../DESIGN.md) and [ADR-0092](../../../../docs/adr/0092-ink-and-signal-color-system.md): cool-neutral light/dark surfaces, cobalt interaction, cool teal for positive outcomes, amber for review, and coral for critical states. Do not restore the former emerald accent as the brand color.

**Owner direction:** Insights remains the initial destination because that is the PRD decision. Keep Trace's existing colors and familiar native sidebar. The Insights content follows `docs/design/trace-redesign.pen`: KPI strip, baseline ring, agent breakdown, and recent session outcomes, fed by `tracectl status` `insights`.

## Insights

- Put Project, Period, and Agent in one compact filter row. Each filter is one menu with a single visible selected value. Do not pair a custom selected-value label with a second picker.
- Prefer the CLI-composed `insights` payload for the unfiltered All-time view. When filters narrow the set, recompose locally with the same gains rules.
- Show available KPIs in a horizontal strip (Back to Baseline, Conditions in Range, Workloads Stopped, Moved to Trash). Pair with Mac Idle Baseline, sessions-by-agent bars, and a Recent Session Outcomes table (Project, Agent, Outcome, Impact, When).
- Keep exact values, units, and useful evidence. Keep the Trash-versus-free-space distinction truthful and accessible. No persistent refresh spinner or helper paragraphs that restate controls.

## Project detail

- The native window title already identifies the selected project. Do not repeat that name as a large heading and again above the Item / Actions list.
- Keep the main surface focused on Item / Actions. Use aligned rows and quiet dividers rather than a large outer card around one continuous list.
- Move the full path, configured agents, and current mode explanation behind a clearly named info control.
- Keep mode, ignored-item and unconfigure actions in the existing project menu. Keep consent and preservation details in the relevant confirmation dialog. Every row action and authored instruction remains available.

**Scope limits:** These rules apply to Insights and selected-project detail only. They do not establish a redesign for setup, Settings, project configuration, or the memory and ignored-item sheets. Current code and [DESIGN.md](../../../../DESIGN.md) are the source for other surfaces.

**Evidence:** owner request to implement `docs/design/trace-redesign.pen` Insights while preserving Ink and Signal and native sidebar; [Insights source](../../../../app/Trace/Views/InsightsGainsView.swift), [CLI insights composer](../../../../cli/trace_runtime/insights.py), [PRD](../../../../docs/prd.md), and [design system](../../../../DESIGN.md).
