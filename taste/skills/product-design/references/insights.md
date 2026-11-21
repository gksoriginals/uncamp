# Trace Insights

**Scope:** the full-page Resource insights surface selected from Home. This guidance applies to the visible content hierarchy and wording; it does not cover a live system dashboard.

Lead with recorded project outcomes, then show task-scoped system readings. Keep the page title, section labels and values concise. Do not repeat the same explanation in the page subtitle, section copy and individual cards. Keep only wording that changes interpretation, such as noting that storage moved to Trash is not a free-space measurement.

For readings, preserve the project, observation time, source and task scope. Keep provenance compact in the card; long source or scope text may truncate visually to one line while remaining available to assistive technology. Mark readings as recorded and task-scoped. Never present them as live status or infer improvement, causality, trends or battery drain from a single reading.

Keep this surface read-only and avoid adding a latest-actions feed or another resource-specific destination. The project cards remain the shared Item / Actions surface for storage and other resource kinds.

**Basis:** owner feedback on the rendered Insights page (21 November 2026), followed by a source review. The page is not yet visually verified after the density change.

**Sources:** `app/Trace/Views/ResourceInsightsPanel.swift`, `app/Trace/Models/ResourceInsights.swift`, `docs/adr/0065-home-projects-insights-settings-discoveries.md` (repository-relative paths).
