---
name: trace-session-end
description: At project-work end, stop workloads this session started unless a keep preference says otherwise, record the baseline score, and leave disk deletion on Trash plus approval. No continuous monitoring.
---

# Trace — session-end cleanup

Trace is an installed skill/plugin: the coding agent decides **when** to use it. Opening the agent alone does not force a run. Hooks only **enqueue** hints. Read `tracectl brief` instead of Trace source. Session end runs `tracectl session-end`. Stranded cues are `tracectl drain-hooks` ([ADR-0070](../../docs/adr/0070-session-baseline-and-idle-mac.md)). This is a bounded session-end or explicitly requested review, not a background monitor.

**Configured projects only:** resolve the Trace project root with `shared.project_root.trace_project_root` (linked worktrees → primary). If `shared.project_scope.skills_may_act(project_root)` is false, stop — do not create `.trace/` or enact.

## Auto path (required when cues exist)

When any of these hold—pending `.trace/hook-queue.jsonl` / `~/.trace/hook-queue.jsonl` for this project, pending `.trace/reconcile-hint.json`, SessionStart wake context, or session end—run this skill:

1. **Wake-up (required when cues exist):** Prefer the command from SessionStart wake context when present (`tracectl full-pass …`, or `python3 "/abs/…/full_pass.py" …` — never macOS `/usr/bin/trace` or a Homebrew `python3.x` path). Otherwise run `tracectl full-pass --project-root <project>` if on PATH, else `python3 <skills>/trace-shared/scripts/full_pass.py --project-root <project>`. It drains hooks and lists Item / Actions; it does not scan for resources. **Running the helper is not finished work** — continue below.
2. **First inventory:** If wake / `needs_inventory` / empty `items`, inventory is **independent of the current user request**. Use the coding-agent harness's available tools and project context to find relevant project-work resources; record findings via the memory writer. Do not treat an optional Trace signal snapshot as exhaustive or skip inventory because this edit did not create a resource. Stacks differ; no Trace folder taxonomy or mandatory discovery command.
3. **Walk** every returned item (and any other current Item / Action). If full-pass returns `setup_review_paths`, inspect each named path and its relevant diff/project context. Classify resource implications and production reach from evidence, research unfamiliar behavior, and record supported findings as ordinary Item / Actions. Multiple distinct findings at the same source path need distinct stable item IDs and anchors; do not hide them by inventing path fragments.
4. **Stop session-owned workloads by default.** Note each one with `tracectl note-workload --session-id ID --file workloads.json` (file or stdin JSON only). At the end, `tracectl session-end --session-id ID` stops the noted process tree and process group, and any process that was not in the session-start baseline, started on or after session start, and has cwd under the project. It rechecks pid, start time, and cwd or command before the signal. A process that started during the session but has cwd outside the project, or whose cwd cannot be read, is a candidate in the session report and is not stopped. Keep-kinds in `.trace/preferences.json` stay. If ownership is unclear, leave it running and say so in one short note. Do not ask a keep/stop/defer question for a workload this session started. Extra cache paths for this session go in `--caches FILE` or stdin JSON `{"cache_paths":["/absolute/path"]}` on session-start or session-end. Cache growth is the delta from the session-start reading of those paths and the platform cache root. `/tmp` scratch is entries created or modified on or after session start.
5. **Disk still needs a yes.** For filesystem Trash, use `consent_check.py --from-memory` (exact path + fingerprint) or this-turn yes. Before Trash of unique files, `rescue_paths.py --path …`. Then Trash (`trash_path.py --consent --expected-fingerprint <hash>`). `record_only` never Trashes. Never empty macOS Trash; never `git worktree remove` / permanent `rm`.
6. **Record every actual stop or removal** via the memory writer / `record.py --events events.json` (a file or stdin, never inline shell text). Use `cleanup.outcome: stopped_default` for a default stop, `kept_always` for a keep preference, `tool_removed` for tool-native removal, and `moved` only for a verified Trash move. Include exact identity. A stop does not claim reclaimed bytes. Follow [cleanup outcomes](../shared/cleanup-records.md).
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
| **default** | Find, decide, record; drain cues; stop session-owned workloads; Trash only with approval | Workload stop is the default. File Trash still needs a yes or exact path+fingerprint |
| **record_only** | Find, decide, record; stop session-owned workloads | **Never Trash.** Workload stop still applies unless the kind is kept |

Recording what you find or create **is the work** — never treat mode as “do nothing.”

## Linked worktrees

Same project as primary. Enact whole-tree removal only via `trash_worktree.py` when authorized (assess → consent → Trash → prune).

Read [item memory](../trace-shared/item-memory.md) or [source](../shared/item-memory.md); receipts in [cleanup outcomes](../trace-shared/cleanup-records.md).
