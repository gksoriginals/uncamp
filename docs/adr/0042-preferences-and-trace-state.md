# ADR-0042: Project preferences.json and Trace-state hard exclude

- **Status:** accepted
- **Date:** 2026-11-19
- **Deciders:** Gopi
- **Related:** [ADR-0039](0039-project-discovery-vs-full-mode.md), [ADR-0041](0041-per-item-suppress.md), [ADR-0040](0040-kind-scoped-item-memory.md)

## Context

Discovery|Full and per-item suppress lived in separate JSON files. Preference files under `.trace/` were incorrectly surfacing as Home Item / Actions (e.g. `project-mode.json` as “Discovery|Full mode persistence”). Regenerable build output and durable preference state are different classes: the former can be Trashed after consent; the latter must never be a cleanup candidate.

## Decision

1. **Canonical project prefs:** `<project>/.trace/preferences.json` holds `mode` and `suppressed_items`. Migrate legacy `project-mode.json` / `suppressed-items.json` on read. Categories stay in `categories.json`.
2. **App Application Support** remains the app-only settings DB (split writers); not merged into project preferences.
3. **Hard exclude Trace state:** any path under a project’s `.trace/` (and Trace’s Application Support store) is never-delete / never Home actionable. Skills must not invent Item / Actions for those paths. Regenerable fixtures under `build/` remain listable with consent.
4. Home minus / Ignored items continue to use `suppressed_items` inside preferences.json.

## Consequences

- One skill-readable prefs file; fewer overwrite races for mode vs suppress.
- Preference/setup_change history may remain in memory but does not appear as cleanup rows.
- Users distinguish volatile build products from durable Trace prefs via skill contract + safety helpers.
