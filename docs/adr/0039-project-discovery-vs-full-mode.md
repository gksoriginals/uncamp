# ADR-0039: Per-project Discovery vs Full mode

- **Status:** superseded by [ADR-0059](0059-collapse-discovery-full-record-only.md) (product behaviour: `default` + optional `record_only`) and [ADR-0087](0087-baseline-first-evidence-backed-retirement.md) (explicit user approval for removal; research supports recommendation)
- **Date:** 2026-11-19
- **Deciders:** Gopi
- **Related:** [ADR-0009](0009-git-aware-worktree-flow.md) (Trash + prune safety; assessor retired in [ADR-0048](0048-retire-worktree-assessor-scripts.md)), [ADR-0034](0034-project-discovery-and-retiring-run.md), [ADR-0047](0047-unknown-kind-research-and-lock.md)

## Context

Multi-session repos need a safe Trace trial: observe storage and fill Item / Actions without Trash and without writing tracked agent docs. Worktree (and every kind) policy is locked Item / Actions; Full-mode Trash was gated by consent and safety rechecks under the historical mode. ADR-0087 requires an explicit user yes for exact retirement in `default`, subject to current mode and all safety rechecks.

## Decision

1. **Per-project mode** stored in `.trace/preferences.json` as `mode`: `discovery` | `full` (app writes; skills read; legacy `project-mode.json` migrates — [ADR-0042](0042-preferences-and-trace-state.md)). That field is the source of truth; the project index may mirror `mode` but must not be required for Home. Every `refresh` / `refreshAutomatically` overlays mode from disk so a stale or mode-less index cannot show Discovery after the user chose Full. Default for new configures (file missing only): **discovery**. Home shows a **Discovery | Full** segmented control on every project card. Install wiring must not overwrite an existing mode.
2. **Discovery (global):** agents and the app **never Trash** any project-work storage (builds, caches, scratch, worktrees, or otherwise). They investigate and write Item / Actions and Decide-later only. Configure uses **local install** (hooks + `.trace/` + `.git/info/exclude`; no `AGENTS.md` / `CLAUDE.md` / `.cursor/rules`).
3. **Full:** same investigation; Trash allowed only after explicit consent and fresh safety rechecks. Switching Discovery → Full may install **standard** tracked rules. Linked worktrees follow locked Item / Actions (ADR-0047); enact via Trash + `git worktree prune`, never `git worktree remove` (ADR-0009 safety; assessor scripts retired in ADR-0048). Native `TrashService` skips Discovery entirely and skips linked worktrees for agent enact.
4. Skill shared `move_to_trash` enforces Discovery for any path under a project with `.trace/`.

## Consequences

- Early trials: leave the project on Discovery; review Item / Actions; flip Full only when ready.
- Skills may investigate and lock kind memory in Discovery; Trash (including linked-worktree enact) only in Full after consent.
- Downgrade Full → Discovery does not auto-strip tracked rules in v1.

## What would change it

Evidence that mode must also be machine-wide, or that Discovery should still allow Trash for an allowlisted path class.
