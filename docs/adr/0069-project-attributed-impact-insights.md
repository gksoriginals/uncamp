# ADR-0069: Project-attributed impact insights

- **Status:** Superseded for the app's Insights destination and presentation by [ADR-0075](0075-ui-simplification.md); session score and bell removal are [ADR-0070](0070-session-baseline-and-idle-mac.md)
- **Date:** 22 November 2026
- **Supersedes:** action-first Insights presentation in ADR-0065 and the cross-project chart grouping in ADR-0068
- **Related:** [ADR-0063](0063-agent-invoked-resource-lifecycle-no-monitor.md), [ADR-0064](0064-harness-owned-discovery-and-resource-scope.md), [ADR-0065](0065-home-projects-insights-settings-discoveries.md), [ADR-0068](0068-evidence-led-resource-charts.md)

## Context

**UI history:** This project-grouped Insights surface is removed by [ADR-0075](0075-ui-simplification.md). Its attribution and measurement caveats remain relevant wherever the underlying observation records are used.

Insights should explain system conditions in the context of projects run by coding agents. A list of cleanup actions and charts mixing readings from different projects says what Trace did or when a host sample was recorded, but does not show which project the sample belongs to. Existing observations are sparse, task-scoped and may describe the whole host rather than an attributable project process.

## Decision

1. Keep the existing full-page Insights destination and call it **Project impact**.
2. Lead with the projects measured and number of recorded task readings. Keep storage moved to Trash as a compact, separate accounting fact; retirements and stops do not lead this health-oriented view.
3. Group all resource-reading charts under their project. Never combine samples from different projects in a single series.
4. Keep separate measures (dimension, name and unit) in separate point charts. Preserve project, timestamp, source, scope and qualifier for every reading.
5. Distinguish whole-host conditions observed during project work from readings attributable to a project-owned process/workload. Do not claim project causation from host-wide readings.
6. Update the shared observation contract and trace-hygienic-setup skill to nudge the harness to capture bounded measurements only when useful to a decision, with process attribution only when available. No Trace-owned monitor, timer, sampler or background polling.
7. Do not show a health score, trend, battery-drain claim or improvement without comparable, scoped evidence. Storage moved to Trash remains distinct from measured free-space change.

## Rationale

The project is the primary attribution context the user cares about. Grouping by project prevents a visually tidy chart from implying that readings across unrelated work belong together. Explicit scope separates system state during a task from measured project process use. The existing local memory contract already supports task-scoped numerical evidence and provenance; the harness remains responsible for discovery and tool choice.

## Consequences

- Insights is a project-organized evidence view, not a whole-Mac dashboard.
- Sparse data remains useful as labeled observations, but does not support a health score or causal ranking.
- More trustworthy comparisons depend on harness-recorded comparable task phases and explicit attribution; unavailable dimensions remain unmeasured.
- Existing action and storage outcomes remain in project cards and storage accounting; Insights does not duplicate latest actions.
- No app-owned collection cadence or monitoring process is introduced.

## Alternatives considered

- **One combined chart for every project:** rejected because it hides ownership and can imply an unsupported common baseline.
- **A system health score:** rejected because current observations do not provide normalized coverage, attribution or a defensible weighting model.
- **Continuous process/system monitoring:** rejected because Trace's model is harness-invoked, task-scoped evidence, not an always-on monitor.
