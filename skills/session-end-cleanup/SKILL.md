---
name: trace-session-end
description: At project-work end, prompt the coding-agent harness to review resources this session started or changed, research their current use, ask whether to keep, stop or defer uncertain workloads, perform authorized actions, and record outcomes. No continuous monitoring.
---

# Trace — session-end cleanup

Trace is an installed skill/plugin: the coding agent decides **when** to use it. Opening the agent alone does not force a run. Hooks only **enqueue** hints; **this skill must drain and act** when cues exist (ADR-0049 / ADR-0059). This is a bounded session-end or explicitly requested review, not a background monitor.

**Configured projects only:** resolve the Trace project root with `shared.project_root.trace_project_root` (linked worktrees → primary). If `shared.project_scope.skills_may_act(project_root)` is false, stop — do not create `.trace/` or enact.

## Auto path (required when cues exist)

When any of these hold—pending `.trace/hook-queue.jsonl` / `~/.trace/hook-queue.jsonl` for this project, pending `.trace/reconcile-hint.json`, SessionStart wake context, or session end—run this skill:

1. **Wake-up (required when cues exist):** Prefer the command from SessionStart wake context when present (`tracectl full-pass …`, or `python3 "/abs/…/full_pass.py" …` — never macOS `/usr/bin/trace` or a Homebrew `python3.x` path). Otherwise run `tracectl full-pass --project-root <project>` if on PATH, else `python3 <skills>/trace-shared/scripts/full_pass.py --project-root <project>`. It drains hooks and lists Item / Actions; it does not scan for resources. **Running the helper is not finished work** — continue below.
2. **First inventory:** If wake / `needs_inventory` / empty `items`, inventory is **independent of the current user request**. Use the coding-agent harness's available tools and project context to find relevant project-work resources; record findings via the memory writer. Do not treat an optional Trace signal snapshot as exhaustive or skip inventory because this edit did not create a resource. Stacks differ; no Trace folder taxonomy or mandatory discovery command.
3. **Walk** every returned item (and any other current Item / Action). If full-pass returns `setup_review_paths`, inspect each named path and its relevant diff/project context. Classify resource implications and production reach from evidence, research unfamiliar behavior, and record supported findings as ordinary Item / Actions. Multiple distinct findings at the same source path need distinct stable item IDs and anchors; do not hide them by inventing path fragments.
4. **Review session-owned workloads** that remain after the task, using evidence from the launch command, process start, exact container/simulator ID or native harness receipt. Track exact identities in this harness session context when launching them (process PID + start time + executable; container ID; simulator UDID). If work is still active, keep it. Session ownership and task completion support a question; they do not grant stop permission. Check current consumers before touching inherited or shared workloads. If ownership, current use or impact is unclear, leave it running and ask. Present eligible decisions together when practical: **keep, stop, or defer**, with identity, purpose, consumers and restart route.
5. **Enact** only a clear current user-authorized choice using this harness's tools. Immediately before stopping, re-identify the exact target and verify its expected identity, project scope and consumers. Stop only that target with a narrow, host-native action; never use broad name-based kill, global container prune or unrelated shutdown. If it is unclear whether the target is shared, do not stop it. In `record_only`, do not stop or remove anything. For filesystem Trash, kind locks are policy, not standing consent for new paths — use `consent_check.py --from-memory` (exact path + fingerprint) or this-turn yes. Before Trash of unique files, `rescue_paths.py --path …`. Then Trash (`trash_path.py --consent --expected-fingerprint <hash>`), prune, replace, consolidate, or tool-native removal the **harness** chooses (`cleanup.outcome: tool_removed` + measure after)—not Trash-only. For **linked worktrees**, do not improvise: `trash_worktree.py --assess-only` then `--consent --expected-fingerprint`. Never empty macOS Trash; never `git worktree remove` / permanent `rm`. Record moved-to-Trash vs free-space delta and `only_copy_in_trash` from trash_path.
6. **Record every actual stop or removal** via the memory writer / `record.py`, even when action-time consent was already given. Use `cleanup.outcome: stopped` for a verified workload stop, `tool_removed` for tool-native removal, and `moved` only for a verified Trash move. Include exact identity and action evidence; never report an attempt or proposal as success. Follow [cleanup outcomes](../trace-shared/cleanup-records.md).
7. **Ask in the coding harness** when unsure or conditions changed; revise locked memory with `decision_reasoning`. Optional deferred note only if the user postpones.
8. **Consume** reconcile hint after the walk (`shared.reconcile_hint.consume_reconcile`).
9. **Update memory** (other outcomes, drop obsolete rows). Mode flip alone is not consent.

## Find, then decide, then enact

1. **Find:** Leftovers from this task **and** existing project-work resources relevant to this session (first inventory, linked worktrees, caches, builds, environments, services, simulators, containers or other actual project work)—**and** repeated expensive agent work worth making cheaper next time. Choose the host/project tools and memories that fit. `find_signals.py --write` / `--diff` is an optional, limited storage snapshot only. Skip suppressed items; never treat `.trace/` as disposable. Do not poll or monitor between task events.
2. **Decide:** Read every Item / Action. Gaps → research → lock kind-scoped instruction (ADR-0047). Standing skip-ask only for exact path+fingerprint approvals on the item (`approvals` field).
3. **Enact:** In `default`, the harness chooses how to perform a user-authorized stop or retirement with its existing tools, then records the verified outcome. In `record_only`, record and ask only; never stop or remove. Trace supplies what/why, while the harness chooses the tools and one-time or repeatable workflow (ADR-0054). Do not create a monitor, daemon, timer or polling loop.

## Project mode

Read `.trace/preferences.json` on the **primary** root.

| Mode | What you do | Destructive enact |
|---|---|---|
| **default** | Find, decide, record; drain cues; walk items; enact clear user-authorized workload stops or artifact retirement | Stops/removals only after harness ask or exact path+fingerprint for file Trash |
| **record_only** | Find, decide, record Item / Actions | **Never stop or remove** |

Recording what you find or create **is the work** — never treat mode as “do nothing.”

## Linked worktrees

Same project as primary. Enact whole-tree removal only via `trash_worktree.py` when authorized (assess → consent → Trash → prune).

Read [item memory](../trace-shared/item-memory.md) or [source](../shared/item-memory.md); receipts in [cleanup outcomes](../trace-shared/cleanup-records.md).
