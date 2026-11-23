# ADR-0068: Evidence-led resource charts

- **Status:** Superseded by [ADR-0069](0069-project-attributed-impact-insights.md) and, for the Insights UI, [ADR-0075](0075-ui-simplification.md); health-score ban superseded by [ADR-0070](0070-session-baseline-and-idle-mac.md)
- **Date:** 22 November 2026
- **Supersedes:** the text-card-only presentation of Insights in ADR-0065
- **Related:** [ADR-0065](0065-home-projects-insights-settings-discoveries.md), [ADR-0067](0067-top-centered-home-navigation.md)

## Context

**UI history:** Resource charts are removed from the app under [ADR-0075](0075-ui-simplification.md). The task-scoped observation contract and evidence limits remain applicable to recorded resource data.

The full-page Insights destination summarized resource outcomes and task readings with large text-and-icon cards. The owner asked for a chart-led presentation. Trace's recorded observations are sparse and can differ by measure, source meaning, unit and task scope; showing a continuous trend without qualification could imply comparability that the evidence does not establish.

## Decision

1. Keep Insights in the existing Home destination and retain its read-only, local-memory behavior.
2. Keep a compact outcomes row, with storage moved to Trash distinct from measured free-space change.
3. Show completed retired and stopped action counts in a horizontal grouped chart by resource type.
4. Show recorded CPU, GPU, memory, temperature and battery readings as point charts. Group points only when dimension, measure name and unit match. Do not connect points; make project, timestamp, source, task scope and qualifier available for each sample.
5. Do not infer trends, causality, improvement, energy savings, battery drain or whole-system health from these charts. Empty dimensions use a compact no-data message.
6. Do not add a latest-actions feed, resource-specific destination, scan, sampler or monitor.

## Rationale

Charts make relationships and recorded samples easier to scan while keeping the evidence boundary visible. Independent points represent the current dogfood evidence honestly, including sparse observations and changing qualifiers. The action chart shows recorded work by type without duplicating project Item / Actions rows.

## Consequences

- The Insights model retains all accepted resource observations instead of only the latest value per dimension.
- Swift Charts is used on the existing macOS 14 baseline.
- Chart accessibility labels identify the measure and include the observation's project, time, source, scope and qualifier.
- A chart remains a summary; the project memory remains the source for full evidence.
- Visual balance and legibility must be inspected at default and minimum supported window sizes.

## Alternatives considered

- **Keep text cards:** rejected because the owner asked for chart-led insights and current cards make comparisons difficult.
- **Connect readings into time-series lines:** rejected because current samples are sparse and may not share measure meaning, task scope or operating state.
- **Add live sampling:** rejected because Insights summarizes agent-recorded project evidence and Trace does not run a system monitor.
