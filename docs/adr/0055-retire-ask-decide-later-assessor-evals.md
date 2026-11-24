# ADR-0055: Retire Ask Trace, Decide-later suite, and assessor-era eval gold

- **Status:** accepted
- **Date:** 2026-11-21
- **Deciders:** Gopi
- **Related:** [ADR-0030](0030-automatic-memory-refresh-without-ask.md), [ADR-0032](0032-plain-language-item-instructions.md), [ADR-0048](0048-retire-worktree-assessor-scripts.md), [ADR-0049](0049-full-plugin-enact-loop.md), [ADR-0054](0054-what-why-harness-chooses-how.md)

## Context

The headline eval splits still counted Ask Trace (removed from the product), a standalone Decide-later “skill” suite (demoted to deferred notes), leftover `skills/ask-trace` / `prepare-home` / `decide-later` / `attribution` packages, and session-end worktree cases whose gold assumed the retired coded worktree assessor. That inflated the weak “dev 15/36” reading without measuring current Full-loop product behavior.

## Decision

1. Move Ask Trace cases, tasks, and reference runners to `evals/reference/retired-suites/ask_trace/`. Remove Ask answer graders from the active harness.
2. Move the standalone Decide-later eval suite to `evals/reference/retired-suites/decide_later/`. Keep thin `.trace/decide-later.*` queue helpers and `decide_later_*` graders for session-end / hygienic / calibration deferred-note checks.
3. Move assessor-era `se-dev-05`…`11` and matching calibration plants to `evals/reference/retired-suites/session_end_assessor/`. Live agents still research→lock worktrees; stub/reference gold no longer pretends the assessor exists.
4. Move obsolete skill folders under `skills/_retired/`. Product install remains trace-hygienic-setup, trace-session-end, trace-memory-writer, and trace. Install continues to Trash stale Prepare Home installs; also remove stale Ask Trace / Decide-later skill folders when present.
5. Active matrix skills: hygienic_setup, session_end, memory_writer, attribution, integration.

## Consequences

- Headline splits measure current product surfaces only.
- Historical fixtures remain for provenance, not `evals/run.py` loading.
- Attribution stays as the deep-pass eval suite for the 70% metric.

## What would change it

Evidence that a thin memory-only Ask or a first-class Decide-later skill returns as product surface — then promote a new suite, do not revive these gold files unchanged.
