# ADR-0065: Home Projects and Insights; discoveries in Settings

- **Status:** superseded for Projects / Insights navigation and the full-page Insights destination by [ADR-0075](0075-ui-simplification.md); the no-health-score sentence is superseded by [ADR-0070](0070-session-baseline-and-idle-mac.md)
- **Date:** 21 November 2026
- **Context:** Owner direction in the UI revamp request
- **Supersedes:** The corner insights overlay and Home Tracked / Unconfigured switch in ADR-0062 and prior Home navigation guidance in the Taste Pack
- **Related:** [ADR-0032](0032-plain-language-item-instructions.md), [ADR-0062](0062-unified-resource-insights-panel.md), [ADR-0063](0063-agent-invoked-resource-lifecycle-no-monitor.md)

## Context

**UI history:** The full-page Insights destination and navigation described here are retained as design history; [ADR-0075](0075-ui-simplification.md) is the current Home direction.

The previous Home has a top Tracked / Unconfigured selector and a lower-corner storage pill that opens a small panel. The panel primarily shows raw measurements, while the product direction calls for outcomes first. Unconfigured projects are setup candidates and fit with project configuration in Settings.

## Decision

1. **Home has two full-content destinations:** a bottom-left Projects / Insights segmented control switches between tracked project cards and a full-page Insights surface. Remove the top Tracked / Unconfigured control and the floating corner panel.
2. **Unconfigured project discoveries live in Settings.** Keep the existing Configure and Dismiss actions and provide an explicit refresh control. The Settings affordance indicates when discoveries are available.
3. **Insights leads with evidence-backed outcomes:** completed retirement actions, workload stops, recorded setup changes and storage moved to Trash. Group completed resource actions by their recorded resource kind. Keep storage accounting distinct; bytes moved to Trash are not a measured free-space delta.
4. **Measurements are supporting context.** Show task-scoped CPU, GPU, memory, temperature and battery readings with project, time, source and scope. Do not infer resource attribution, battery drain, or improvement from a single observation or resource category. Use “improved” only with comparable evidence.
5. **No latest-actions feed or resource-specific destination.** Project cards remain the shared Item / Actions surface for every resource type. Insights reads local records and does not scan, call a model, monitor, or enact actions.

## Consequences

- The Insights page can use the full Home content area for summary cards, completed-action breakdowns, and readings.
- Existing panel presentation code is replaced by the full-page view; data remains local and read-only.
- Measurement and action claims stay separate, so missing action history cannot be filled by interpreting a sensor reading.
- Earlier recommendations for a compact corner card and Tracked / Unconfigured top picker are retained as historical design, not current behavior.
