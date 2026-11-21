# ADR-0045: Discovery→Full reconcile hint

- **Status:** accepted
- **Date:** 2026-11-19
- **Deciders:** Gopi
- **Related:** [ADR-0039](0039-project-discovery-vs-full-mode.md), [ADR-0043](0043-decision-reasoning-log.md)

## Context

After Discovery fills Item / Actions, flipping Full should wake the coding agent to re-read those items and act under Full rules. Auto-Trashing on mode change or on every harness start would violate consent. Hooks must stay enqueue-only.

## Decision

1. When preferences mode flips **discovery → full**, write `<project>/.trace/reconcile-hint.json` with `status: pending` (app + Python `write_preferences`).
2. Skills peek the hint on the next **Trace skill run** (not merely opening the coding agent). Hooks stay enqueue-only.
3. In **Full**, every session-end (and relevant hygienic) pass **walks every current Item / Action**, follows clear approvals, asks otherwise; the hint is an extra wake-up after a mode flip, then `status: consumed`.
4. **Enact** is plugin use under [ADR-0049](0049-full-plugin-enact-loop.md): Full-mode rule + session-end **must** drain hooks/reconcile and enact locked approvals. Trace does not force a run merely by opening the IDE, but must not leave Full cues unconsumed across session end.
5. The mode flip is **not** Trash consent.

## Consequences

- Dogfood can flip Full and observe a reconcile pass without silent mass deletion.
- Hint lives under `.trace/` (hard-excluded from cleanup).
- Full session-end drains cues and walks all items; ask in harness on conflict (ADR-0049).
