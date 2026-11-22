# Trace Insights

**Scope:** the full-page Project impact surface selected from Home. It explains system conditions in relation to coding-agent project work; it is not a live system dashboard.

Group recorded readings and charts by project. Show whole-host conditions during a project task separately from measurements attributable to project-owned processes. Use independent points and keep dimensions/measures separate. Never combine readings from different projects into one series. Do not add a health score, causal ranking or improvement claim without adequate comparable evidence. Storage moved to Trash is secondary accounting context, separate from measured free-space change.

For each reading, preserve project, observation time, source, task scope, attribution class and qualifier. If samples are sparse or incomparable, show them as isolated observations and do not imply a trend. Mark readings as recorded and task-scoped. Never present them as live status or infer improvement, causality, energy savings or battery drain from them.

Keep this surface read-only and avoid adding a latest-actions feed or another resource-specific destination. The project cards remain the shared Item / Actions surface for storage and other resource kinds.

**Basis:** owner direction to make Insights explain system health in the context of projects run by coding agents (22 November 2026), followed by implementation and rendered verification.

**Sources:** `app/Trace/Views/ResourceInsightsPanel.swift`, `app/Trace/Models/ResourceInsights.swift`, `skills/shared/resource-observations.md`, `docs/adr/0069-project-attributed-impact-insights.md` (repository-relative paths).
