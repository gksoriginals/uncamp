# ADR-0043: Append-only decision reasoning log (not UI)

- **Status:** accepted
- **Date:** 2026-11-19
- **Deciders:** Gopi
- **Related:** [ADR-0032](0032-plain-language-item-instructions.md), [ADR-0042](0042-preferences-and-trace-state.md)

## Context

After skill runs we need to review *why* an agent chose a particular Item action (especially Builds). That reasoning is for offline observation, not for Home or the detailed-memory editor. Putting it in `why` or a UI caption mixes durable instructions with ephemeral judgment notes.

## Decision

1. Skills pass `decision_reasoning` on `item_instruction` events to `record.py`.
2. The recorder appends one JSON line to `<project>/.trace/decision-log.jsonl` and strips the field before writing memory notes.
3. Review via `trace/scripts/items.py --review` (or reading the JSONL). The app does not surface this log.

## Consequences

- Home / Item memory stay instruction-focused ([ADR-0032](0032-plain-language-item-instructions.md) no why column).
- The log lives under `.trace/` and stays hard-excluded from cleanup ([ADR-0042](0042-preferences-and-trace-state.md)).
