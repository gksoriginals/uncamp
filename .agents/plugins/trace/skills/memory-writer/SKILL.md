---
name: trace-memory-writer
description: Preserve current plain-language item instructions, revisions, evidence and actual outcomes when project-work resources or user decisions change.
---

# Trace — memory writer

**Configured projects only:** resolve `shared.project_root.trace_project_root(cwd)` first (linked worktrees → primary). Then if `shared.project_scope.skills_may_act(project_root)` is false, stop — do not create `.trace/` or append memory on unconfigured repos.

Use one current item instruction with full detailed context and a concise table action. Keep the user decision, caveats, consumers, conditions and evidence together. User edits and chat corrections are instructions; preserve their scope and follow them when applicable. Do not invent permission or convert an old outcome into an enduring rule. When the agent researches a previously unknown kind (any project-work class), persist the resulting kind-scoped instruction with `decision_reasoning` so later sessions treat it as **locked** until conflict (ADR-0047)—do not leave policy only in chat.

Append a new revision when instructions change, linking the previous revision. Preserve history and native cleanup receipts; do not rewrite old notes, create competing active instructions, or maintain category-level behavior summaries. Use meaningful item names/groups, not a fixed resource taxonomy. When uncertain, **ask in the coding harness first**; only if the user defers, record a thin deferred note (legacy Decide-later / optional bell). The harness interprets the instruction; Trace does not parse prose into actions.

Read the shared [item memory contract](../trace-shared/item-memory.md) ([source](../shared/item-memory.md)) for the v1 fields and revision rules. Write with this skill's `scripts/record.py --project-root /project --project-id id --events events.json`. On each new or revised `item_instruction`, include a `decision_reasoning` string on the event JSON; the recorder appends it to `.trace/decision-log.jsonl` (not the app UI). Source installations use `../shared/`; installed hosts use `../trace-shared/`. Record resource and decision changes during the task, not from hooks. Never move or delete resources from the memory writer. In `record_only` mode this skill only updates Item / Actions memory; Trash remains forbidden for the whole project. Standing exact approvals belong on `item_instruction.approvals` as `{path, fingerprint}` (optional `scope`, `granted_at`, `source`).
