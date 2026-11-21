# ADR-0049: Full-mode plugin enact loop

- **Status:** accepted
- **Date:** 2026-11-21
- **Deciders:** Gopi
- **Related:** [ADR-0039](0039-project-discovery-vs-full-mode.md), [ADR-0045](0045-full-mode-reconcile-hint.md), [ADR-0047](0047-unknown-kind-research-and-lock.md), [ADR-0014](0014-v1-install-unit.md)

## Context

example dogfood showed Trace as a strong record/safety layer but not a self-running loop: hooks enqueued and were never consumed; agents did not run Trace unprompted; Decide-later added multi-step friction. The product moved from skills-only to a plugin with hooks, rules, and memory. Full mode should use those capabilities to enact locked hygiene plans.

## Decision

1. **Research → lock → enact** remains the spine (ADR-0047). Discovery only researches and locks; never destructive enact.
2. **Full + configured:** hooks stay **fast enqueue-only**. The Full-mode project rule and session-end skill **must** drain hook/reconcile cues and walk locked Item / Actions, then **enact** clear approvals. Opening the IDE alone still does not force a run; a Trace skill run (triggered by rule on session end / pending cues) does.
3. **Hygiene actions** come from research/memory—not Trash-only. Enact may Trash, prune, replace, consolidate, or run tool-native steps. **Emptying macOS Trash** is the user’s job; Trace does not empty or monitor Trash.
4. **Uncertainty:** ask **in the coding harness** first. Deferred answers may use a notification. Decide-later is not a required multi-click path for ordinary doubts.
5. **Linked worktrees** of one git repo are **one Trace project**: resolve cwd to the primary checkout; all `.trace/` state lives there.
6. On conflict (failed recheck, changed dependents/source-of-truth, user correction), ask, revise locked memory, then follow the new lock next run.

## Consequences

- Rule text and skills require Full drain→walk→enact.
- `skills_may_act` and memory paths use primary-root resolution.
- ADR-0045’s “skills peek hint on next Trace run” becomes mandatory Full session-end behavior when cues exist—not optional.
- Decide-later demoted to optional deferred notes; primary uncertainty UX is in-agent ask.

## What would change it

Evidence that stop-hook latency cannot allow even enqueue, or that Full auto-enact causes regrets without exact-path consent—then tighten consent wording without abandoning the loop.
