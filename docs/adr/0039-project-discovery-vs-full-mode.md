# ADR-0039: Per-project Discovery vs Full mode

- **Status:** accepted
- **Date:** 2026-11-19
- **Deciders:** Gopi
- **Related:** [ADR-0009](0009-git-aware-worktree-flow.md) (worktree assess/execute), [ADR-0034](0034-project-discovery-and-retiring-run.md)

## Context

example and other multi-session repos need a safe Trace trial: observe storage and fill Item / Actions without Trash and without writing tracked agent docs. ADR-0009 defines when a linked worktree may be proposed for removal; that execute path must stay gated. A single project-level mode is clearer than scattered “local install” and “refuse worktrees” switches.

## Decision

1. **Per-project mode** stored in `.trace/preferences.json` as `mode`: `discovery` | `full` (app writes; skills read; legacy `project-mode.json` migrates — [ADR-0042](0042-preferences-and-trace-state.md)). That field is the source of truth; the project index may mirror `mode` but must not be required for Home. Every `refresh` / `refreshAutomatically` overlays mode from disk so a stale or mode-less index cannot show Discovery after the user chose Full. Default for new configures (file missing only): **discovery**. Home shows a **Discovery | Full** segmented control on every project card. Install wiring must not overwrite an existing mode.
2. **Discovery (global):** agents and the app **never Trash** any project-work storage (builds, caches, scratch, worktrees, or otherwise). They investigate and write Item / Actions and Decide-later only. Configure uses **local install** (hooks + `.trace/` + `.git/info/exclude`; no `AGENTS.md` / `CLAUDE.md` / `.cursor/rules`).
3. **Full:** same investigation; Trash allowed only after explicit consent and fresh safety rechecks. Switching Discovery → Full may install **standard** tracked rules. Linked worktrees follow locked Item / Actions (ADR-0047); enact via Trash + `git worktree prune`, never `git worktree remove` (ADR-0009 safety; assessor scripts retired in ADR-0048). Native `TrashService` skips Discovery entirely and skips linked worktrees for agent enact.
4. Skill shared `move_to_trash` enforces Discovery for any path under a project with `.trace/`.

## Consequences

- example trials: leave the project on Discovery; review Item / Actions; flip Full only when ready.
- ADR-0009 assessment runs in both modes; execute only in Full.
- Downgrade Full → Discovery does not auto-strip tracked rules in v1.

## What would change it

Evidence that mode must also be machine-wide, or that Discovery should still allow Trash for an allowlisted path class.
