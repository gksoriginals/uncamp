---
name: trace-session-end
description: Resolve project-work storage left by a task using current item instructions, record outcomes, and ask in-harness when unsure.
---

# Trace — session-end cleanup

Trace is an installed skill/plugin: the coding agent decides **when** to use it. Opening the agent alone does not force a run. Hooks only **enqueue** hints; **this skill must drain and act** when Full and cues exist (ADR-0049).

**Configured projects only:** resolve the Trace project root with `shared.project_root.trace_project_root` (linked worktrees → primary). If `shared.project_scope.skills_may_act(project_root)` is false, stop — do not create `.trace/` or enact.

## Full auto path (required when cues exist)

When mode is **Full** and any of these hold—pending `.trace/hook-queue.jsonl` / `~/.trace/hook-queue.jsonl` for this project, pending `.trace/reconcile-hint.json`, or session end—run this skill:

1. **Wake-up (required):** `python3 <skills>/trace-shared/scripts/full_pass.py --project-root <cwd>` (source tree: `shared/scripts/full_pass.py`). It drains hooks, marks cue-to-run coverage, peeks the reconcile hint, lists locked Item / Actions, and surfaces `trash_only_copy_risks`. Do not skip this when cues exist.
2. **Walk** every returned item (and any other current Item / Action).
3. **Enact** clear approvals using harness tools. Kind locks are policy, not standing Trash consent for new paths — use `consent_check.py` (exact path + fingerprint) or this-turn yes. Before Trash of unique files, `rescue_paths.py --path …`. Then Trash (`trash_path.py --consent --expected-fingerprint <hash>`), prune, replace, consolidate, or tool-native steps the **harness** chooses (`cleanup.outcome: tool_removed` + measure after)—not Trash-only and not Trace store adapters. For **linked worktrees**, do not improvise: `trash_worktree.py --assess-only` then `--consent --expected-fingerprint`. Never empty macOS Trash; never `git worktree remove` / permanent `rm`. Record moved-to-Trash vs free-space delta and `only_copy_in_trash` from trash_path. Mention open only-copy Trash risks in the short outcome.
4. **Ask in the coding harness** when unsure or conditions changed; revise locked memory with `decision_reasoning`. Do not park ordinary doubts in a multi-click Decide-later flow; optional deferred note/notification only if the user postpones.
5. **Consume** reconcile hint after the walk (`shared.reconcile_hint.consume_reconcile`).
6. **Update memory** (outcomes, drop obsolete rows). Mode flip alone is not consent. Coverage ledger: full_pass already records the skill follow for drained cues.

## Find, then decide, then enact

1. **Find:** Leftovers from this task and related project work—builds, caches, containers, images, apps/bundles, environments, worktrees, models, data, fixtures, scratch, and similar—**and** repeated expensive agent work that should become a cheap re-run next time. Prefer `find_signals.py --write` (worktrees, sizes, lockfile hashes, docker df) plus harness tools and memories. Prefer primary-root paths. Skip suppressed items; never treat `.trace/` as disposable.
2. **Decide:** Read every Item / Action. Gaps → research → lock kind-scoped instruction (ADR-0047). Lock outcomes (including “make this pass cheap next time”); the harness chooses how from its capabilities and repo design (ADR-0054). Follow locks until conflict. Standing skip-ask only for exact path+fingerprint approvals.
3. **Enact:** Full only, per locked scope after rechecks—Trash, prune, replace, consolidate, or tool-native steps the harness picks using its available capabilities. Discovery never destructive enact. Trace supplies short, clear outcomes; the harness chooses how to present them—no hardcoded UX surface.

## Project mode

Read `.trace/preferences.json` on the **primary** root.

| Mode | What you do | Destructive enact |
|---|---|---|
| **Discovery** | Investigate, lock Item / Actions; ask in harness when unsure | **Never** |
| **Full** | Drain cues; walk every Item / Action; enact clear approvals; ask on conflict | Allowed after locked approval + safety recheck |

Prefer **kind-scoped** memories when policy is shared; path exceptions when needed.

## Linked worktrees

Same project as primary. Resolve with `shared/scripts/project_root.py`. Enact whole-tree removal only via `trash_worktree.py` when the locked instruction authorizes it (assess → consent → Trash → prune).

Read [item memory](../trace-shared/item-memory.md) or [source](../shared/item-memory.md); receipts in [cleanup outcomes](../trace-shared/cleanup-records.md).
