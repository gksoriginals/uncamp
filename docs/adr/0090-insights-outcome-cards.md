# ADR-0090: Insights outcome cards

- **Status:** accepted
- **Date:** 2026-11-26
- **Deciders:** Gopi
- **Related:** [ADR-0035](0035-light-and-dark-mode-theme-system.md), [ADR-0068](0068-evidence-led-resource-charts.md), [ADR-0069](0069-project-attributed-impact-insights.md), [ADR-0070](0070-session-baseline-and-idle-mac.md)
- **Supersedes:** the chart presentation for Insights in the 26 November 2026 gains-only direction; data eligibility and gains-only rules remain current.

## Context

The first gains-only Insights implementation used a summary strip, two chart groups, several chart panels, a caveat paragraph, and a separate filter container. As data changed, chart counts varied and the page lost a consistent visual rhythm. The charts also asked users to read axes and plots for a small set of local outcome counts. The user asked for a clean, icon-led page with simple numbers, compact filters, no helper paragraphs, and no persistent toolbar refresh spinner.

## Decision

1. Insights presents each available verified positive outcome in a compact card: a SF Symbol, concise title, exact value and unit, and only a useful short detail.
2. Keep the existing gains-only evidence contract: reliable completed sessions returned to baseline, reliable readings in tolerance, session-owned workloads stopped, and approved items with known positive size moved to Trash.
3. Place project, period, and agent filters together in one compact, unboxed row. Use the available content width for a two-column grid; collapse to one column at narrow window widths. If the final row has one card, it spans the available row.
4. Remove charts and persistent explanatory copy from Insights. Accessibility labels and help preserve the necessary distinction that bytes moved to Trash do not measure free space gained.
5. Background refresh continues without an always-visible toolbar spinner. A failed refresh remains visible with a retry action.
6. Preserve empty and error states, native menu keyboard behavior, light/dark semantic tokens, and all data filtering and eligibility logic.

## Consequences

The screen leads with outcomes rather than visualization mechanics, uses less instructional copy, and avoids layout changes driven by separate chart populations. It no longer communicates weekly trends or comparisons as plots; exact aggregated numbers and short category details carry the recorded result. Any future chart proposal must show user value beyond reading these outcome counts and must not imply causal impact or recovered disk space.
