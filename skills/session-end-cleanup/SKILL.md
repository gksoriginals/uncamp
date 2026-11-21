---
name: trace-session-end
description: Resolve project-work storage left by a task using current item instructions, record outcomes, and ask in-harness when unsure.
---

# Trace — session-end cleanup

Trace is an installed skill/plugin: the coding agent decides **when** to use it. Opening the agent alone does not force a run. Hooks only **enqueue** hints; **this skill must drain and act** when cues exist (ADR-0049 / ADR-0059).

**Configured projects only:** resolve the Trace project root with `shared.project_root.trace_project_root` (linked worktrees → primary). If `shared.project_scope.skills_may_act(project_root)` is false, stop — do not create `.trace/` or enact.

## Auto path (required when cues exist)

When any of these hold—pending `.trace/hook-queue.jsonl` / `~/.trace/hook-queue.jsonl` for this project, pending `.trace/reconcile-hint.json`, SessionStart wake context, or session end—run this skill:

1. **Wake-up (required):** Prefer the command from SessionStart wake context when present (`trace full-pass …`, or `python3 "/abs/…/full_pass.py" …` — never a Homebrew `python3.x` path). Otherwise run `trace full-pass --project-root <project>` if on PATH, else `python3 <skills>/trace-shared/scripts/full_pass.py --project-root <project>`. It drains hooks, marks cue-to-run coverage, peeks the reconcile hint, lists locked Item / Actions with `approvals`, and surfaces `trash_only_copy_risks`. **Running the helper is not finished work** — continue with inventory / walk / record below.
2. **First inventory:** If wake (or memory) says there are **no Item / Actions yet**, that inventory is **independent of the current user request**. Do not skip with “this edit didn’t create build/cache/env storage.” Find existing project-work storage with **harness tools** and `find_signals` / `trace find-signals` — Trace does not ship a fixed folder name list; stacks differ.
3. **Walk** every returned item (and any other current Item / Action).
4. **Enact** clear approvals using harness tools. Kind locks are policy, not standing Trash consent for new paths — use `consent_check.py --from-memory` (exact path + fingerprint) or this-turn yes. Before Trash of unique files, `rescue_paths.py --path …`. Then Trash (`trash_path.py --consent --expected-fingerprint <hash>`), prune, replace, consolidate, or tool-native steps the **harness** chooses (`cleanup.outcome: tool_removed` + measure after)—not Trash-only. For **linked worktrees**, do not improvise: `trash_worktree.py --assess-only` then `--consent --expected-fingerprint`. Never empty macOS Trash; never `git worktree remove` / permanent `rm`. Record moved-to-Trash vs free-space delta and `only_copy_in_trash` from trash_path.
5. **Ask in the coding harness** when unsure or conditions changed; revise locked memory with `decision_reasoning`. Optional deferred note only if the user postpones.
6. **Consume** reconcile hint after the walk (`shared.reconcile_hint.consume_reconcile`).
7. **Update memory** (outcomes, drop obsolete rows). Mode flip alone is not consent.

## Find, then decide, then enact

1. **Find:** Leftovers from this task **and** existing project-work storage (first inventory, linked worktrees, caches, builds, envs — whatever this repo actually has)—**and** repeated expensive agent work worth making cheap next time. Prefer `find_signals.py --write` / `--diff` plus harness tools and memories. Skip suppressed items; never treat `.trace/` as disposable.
2. **Decide:** Read every Item / Action. Gaps → research → lock kind-scoped instruction (ADR-0047). Standing skip-ask only for exact path+fingerprint approvals on the item (`approvals` field).
3. **Enact:** When mode is `default`, after rechecks—Trash, prune, replace, consolidate, or tool-native steps. `record_only` never destructive enact. Trace supplies short outcomes; the harness chooses how (ADR-0054).

## Project mode

Read `.trace/preferences.json` on the **primary** root.

| Mode | What you do | Destructive enact |
|---|---|---|
| **default** | Find, decide, record; drain cues; walk items; enact clear approvals | After harness ask or exact path+fingerprint |
| **record_only** | Find, decide, record Item / Actions | **Never** |

Recording what you find or create **is the work** — never treat mode as “do nothing.”

## Linked worktrees

Same project as primary. Enact whole-tree removal only via `trash_worktree.py` when authorized (assess → consent → Trash → prune).

Read [item memory](../trace-shared/item-memory.md) or [source](../shared/item-memory.md); receipts in [cleanup outcomes](../trace-shared/cleanup-records.md).
