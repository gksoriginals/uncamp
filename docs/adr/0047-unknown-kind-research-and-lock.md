# ADR-0047: Unknown kinds — research, lock memory, reopen on conflict

- **Status:** accepted
- **Date:** 2026-11-21
- **Deciders:** Gopi
- **Related:** [ADR-0028](0028-memory-is-context-not-authority.md), [ADR-0029](0029-resource-behavior-changes-trigger-memory-updates.md), [ADR-0040](0040-kind-scoped-item-memory.md), [ADR-0043](0043-decision-reasoning-log.md), [ADR-0046](0046-mole-not-trace-cleanup.md)

## Context

example readiness pressure pushed Trace toward growing **kind-specific assessors** in shared Python (worktree unique-ignored twins, regenerable name lists as product truth, and similar). That duplicates what the coding agent already does well—research a new class of storage, read this repo and live evidence, and write Item / Actions—and does not scale to every project-work kind.

## Decision

1. **One loop for every project-work kind** (builds, caches, deps, environments, containers, images, worktrees, models, data, fixtures, unknowns, …)—not a worktree-only path.
2. When find surfaces storage **without** a usable current kind or path instruction: the coding agent **researches** what it is and how to deal with it, **reviews this codebase and evidence**, then writes a **kind-scoped** `item_instruction` (path exception only when policy diverges) with `decision_reasoning`.
3. That instruction is **locked** for later sessions: follow it without re-deriving policy from scratch. Lock is operational stickiness, not a veto over the user’s current explicit request (ADR-0028).
4. **Reopen** the lock only on conflict: user correction or deferral, Decide-later resolution, failed safety recheck, evidence that dependents / recreation cost / source-of-truth changed, or unresolved “I’m not sure.” A new session alone is not conflict.
5. Shared code stays **thin safety and enact helpers** (Trash, fingerprint, never-delete, Discovery|Full, suppressions, configured-project gate). Helpers do not invent kind policy. Kind-specific assessor growth is rejected as the product spine.

## Consequences

- Skills and `item-memory.md` spell the gap → research → lock → reopen loop.
- ADR-0009 safety remains (never `git worktree remove`; Trash then prune). Coded assessor/remove scripts are removed ([ADR-0048](0048-retire-worktree-assessor-scripts.md)).
- Mole and other whole-Mac cleaners stay out of identification (ADR-0046).
