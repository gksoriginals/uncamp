# ADR-0042: Project preferences.json and Trace-state protection

- **Status:** accepted
- **Date:** 2026-11-19
- **Amended:** 2026-11-24
- **Deciders:** Gopi
- **Related:** [ADR-0039](0039-project-discovery-vs-full-mode.md), [ADR-0041](0041-per-item-suppress.md), [ADR-0094](0094-situation-based-shared-project-guidance.md)

## Context

Discovery|Full and per-item suppress lived in separate JSON files. Preference files under `.trace/` were incorrectly surfacing as Home Item / Actions (e.g. `project-mode.json` as “Discovery|Full mode persistence”). Regenerable build output and durable preference state are different classes. A blanket `.trace/` lock also trapped disposable app-check fixtures in `.trace/tmp/`, so the Trash boundary now distinguishes temporary output from durable Trace records.

## Decision

1. **Canonical project prefs:** `<project>/.trace/preferences.json` holds `mode` and `suppressed_items`. Migrate legacy `project-mode.json` / `suppressed-items.json` on read. Resource guidance is stored separately in the current project memory contract.
2. **App Application Support** remains the app-only settings DB (split writers); not merged into project preferences.
3. **Protect durable Trace state:** project `.trace/` and the Trace Application Support store remain excluded from cleanup discovery and Home actions. At the Trash boundary, exact descendants of project `.trace/tmp/` are the narrow exception: in `default` mode they may be moved to Trash under an exact user instruction or complete evidence-backed decision, with fingerprint recheck and all never-touch/scope/Git checks ([ADR-0087](0087-baseline-first-evidence-backed-retirement.md)). The `.trace/tmp/` directory itself, symlinks escaping it, and every other Trace-state path remain protected. `record_only` still forbids disk retirement.
4. Home minus / Ignored items continue to use `suppressed_items` inside preferences.json.

## Consequences

- One skill-readable prefs file; fewer overwrite races for mode vs suppress.
- Preference/setup_change history may remain in memory but does not appear as cleanup rows.
- Users distinguish volatile build products from durable Trace prefs via skill contract + safety helpers.
- Temporary inputs and fixtures can be cleared without weakening protection for durable preferences, memory, logs, or app state.
