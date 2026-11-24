# ADR-0047: Unknown resources — research, record, reopen on conflict

- **Status:** accepted; kind-scoped catalog framing superseded by [ADR-0084](0084-project-learned-resource-lifecycle.md)
- **Date:** 2026-11-21
- **Deciders:** Gopi
- **Related:** [ADR-0028](0028-memory-is-context-not-authority.md), [ADR-0029](0029-resource-behavior-changes-trigger-memory-updates.md), [ADR-0040](0040-kind-scoped-item-memory.md), [ADR-0043](0043-decision-reasoning-log.md), [ADR-0046](0046-mole-not-trace-cleanup.md)

## Context

Readiness pressure pushed Trace toward growing **kind-specific assessors** in shared Python (worktree unique-ignored twins, regenerable name lists as product truth, and similar). That duplicates what the coding agent already does well—research a new class of storage, read this repo and live evidence, and write Item / Actions—and does not scale to every project-work kind.

## Decision

1. **One loop for every project-work resource**, not a worktree-only path or a fixed list of supported kinds.
2. When project work creates, changes, or reveals a resource with no usable exact instruction, the coding agent researches what it is and how this project manages it, reviews current configuration and evidence, then writes a scoped `item_instruction` with `decision_reasoning`. The instruction covers the identified resource and project conditions; a kind label does not make it apply to other resources.
3. That instruction is **locked** for later sessions: follow it without re-deriving policy from scratch. Lock is operational stickiness, not a veto over the user’s current explicit request (ADR-0028).
4. **Reopen** the lock only on conflict: user correction or deferral, Decide-later resolution, failed safety recheck, evidence that dependents / recreation cost / source-of-truth changed, or unresolved “I’m not sure.” A new session alone is not conflict.
5. Shared code supplies **generic safety and recordkeeping** (Trash, fingerprints, protected paths, suppressions, configured-project gate, and the existing process lifecycle). It does not invent resource policy, dispatch by kind, or execute commands read from memory. Kind-specific assessors and action adapters are rejected as the product spine; see ADR-0084.

## Consequences

- Skills and `item-memory.md` spell the gap → research → lock → reopen loop.
- ADR-0009 safety remains (never `git worktree remove`; Trash then prune). Coded assessor/remove scripts are removed ([ADR-0048](0048-retire-worktree-assessor-scripts.md)).
- Mole and other whole-Mac cleaners stay out of identification (ADR-0046).
