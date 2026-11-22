# ADR-0041: Per-item suppress (Home minus)

- **Status:** accepted
- **Date:** 2026-11-19
- **Deciders:** Gopi
- **Related:** [ADR-0032](0032-plain-language-item-instructions.md), [ADR-0039](0039-project-discovery-vs-full-mode.md), [ADR-0040](0040-kind-scoped-item-memory.md)

## Context

Home needs a durable way to remove an item from Trace’s attention so skills do not investigate, propose, or Trash it. Plain-language “Leave alone” is unreliable (no action parser). App Settings `neverTouch` lives outside `.trace/` and is not loaded by everyday skill sessions. Project `.trace/opt-out` turns off the whole project.

## Decision

1. **Source of truth:** `suppressed_items` inside `<project>/.trace/preferences.json` (app writes; skills read; see [ADR-0042](0042-preferences-and-trace-state.md)). Legacy `suppressed-items.json` migrates on read.
2. **Home minus** confirms, then writes suppress entries keyed by `location` (`category:<kind>` or absolute path) and optional `what_id`. Coalesce display ids are never stored—expand to kind location or member paths.
3. **Full suppress:** hide from Home Item / Actions; skills skip investigate / revise / propose / Trash for matches (including paths under a suppressed kind). Restore via project menu **Ignored items…**.
4. **Not a fourth skill.** Suppression checks in shared `preferences.py` + skill contract lines + Trash/table gates. Native `TrashService` also skips suppressed paths.
5. **Distinct from** Settings never-touch (Trash-only path list in app DB) and project opt-out (whole project).

## Consequences

- Skills honor suppressions without the app open.
- History in `.trace/memory` remains; suppressions only remove current attention.
- Kind suppress covers concrete paths of that kind until restored.
