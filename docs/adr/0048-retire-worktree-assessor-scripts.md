# ADR-0048: Retire coded worktree assessor / remove scripts

- **Status:** accepted
- **Date:** 2026-11-21
- **Deciders:** Gopi
- **Related:** [ADR-0009](0009-git-aware-worktree-flow.md), [ADR-0039](0039-project-discovery-vs-full-mode.md), [ADR-0047](0047-unknown-kind-research-and-lock.md)

## Context

ADR-0009 described merge/clean/in-use/ignored checks and a `remove_worktree` helper. Those scripts became a footgun: broken in-use/regenerable checks overrode locked Item / Actions, and example readiness pressure pushed more kind-specific Python instead of agent research (ADR-0047).

The scripts were unused by the app and by live skills after the research→lock pivot; they only existed as importable helpers and unit tests.

## Decision

1. **Remove** `skills/shared/worktrees.py`, `assess_worktree.py`, and `remove_worktree.py` (and dogfood copies).
2. **Keep** ADR-0009 safety: never `git worktree remove` / permanent `rm`; Trash then prune; journal/repair notes remain guidance for the coding agent when enacting.
3. **Policy** for worktrees (and every kind) is locked Item / Actions via ADR-0047. Enact uses harness Trash (`shared.trash` / macOS Trash) + fingerprint/consent and normal git tools—not a Trace assessor oracle.
4. The app continues to skip linked worktrees in `TrashService` so Home does not half-remove a tree without prune; reason `linked-worktree-agent-enact`.

## Consequences

- No coded worktree policy engine to maintain or example-specialize.
- Eval cases that assumed the assessor spine remain historical / stub-scored until rewritten for research→lock behavior.
- ADR-0009’s assessment flowchart is historical guidance for agents writing kind memory, not a shipped script contract.
