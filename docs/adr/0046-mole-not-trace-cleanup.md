# ADR-0046: Mole is not Trace’s cleanup backend

- **Status:** accepted
- **Date:** 2026-11-21
- **Deciders:** Gopi
- **Related:** [ADR-0001](0001-shed-to-trace.md), [ADR-0009](0009-git-aware-worktree-flow.md)

## Context

[Mole](https://github.com/tw93/mole) (`mo clean` / `purge` / `uninstall`) is a capable whole-machine cleaner with an agent skill. Dogfood readiness pressure raised whether Trace should outsource file cleanup to Mole and keep only “intelligence” in the coding agent.

## Decision

1. **Trace does not use Mole as its item identification or cleanup spine.** Trace stays project-work find→decide→enact with Item / Actions, Discovery|Full, Trash+fingerprint consent, and kind-memory research→lock (including worktrees via ADR-0047; Trash + prune safety from ADR-0009).
2. Mole’s permanent deletes, age/path heuristics, and whole-Mac scope conflict with Trace firm rules (Trash-only defaults, provenance, no age-as-disposability).
3. A thin, post-authorization adapter to a Trash-safe Mole path may be reconsidered later; it is not part of current dogfood readiness.

## Consequences

- Near-term work focuses on configured-project skill gates and kind-memory research/lock (ADR-0047), not outsourcing cleanup to Mole.
- Coding-agent abstraction remains: Trace supplies what/why; the harness enacts with its tools—not a third-party cleaner driving Home.
