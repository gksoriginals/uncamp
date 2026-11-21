---
name: trace
description: Show or discuss the project's Item / Actions table with /trace, inspect an item's full memory, and compose revised instructions with the user.
---

# Trace — items and actions

**Configured projects only:** resolve `shared.project_root.trace_project_root(cwd)` first (linked worktrees → primary). Then if `shared.project_scope.skills_may_act(project_root)` is false, say Trace is not configured for this project and stop (do not create `.trace/`).

When the user invokes /trace or asks for the table, run this skill's `scripts/items.py --project-root /project` and show the Item / Action table. This is a local read, not a cleanup run. Use `--json` when stable item ids and revision ids are needed. In hosts that expose skills through a picker, select the `trace` skill. Respect project opt-out.

When the user asks about or changes an item, read its full memory and relevant history, not just the table summary. Converse naturally to reconcile the change with caveats and consumers. Save a clear user instruction through the memory writer as a new `item_instruction`, refresh the table, and state the resulting behavior (that revision **locks** until conflict per ADR-0047). Clarify consequential ambiguity, without another approval ceremony for a clear instruction. App update tasks receive a user-edited action or full memory, reconcile it with existing caveats and save the revision without a chat interface. If consequential ambiguity remains, preserve safe constraints and record uncertainty rather than wait for follow-up.

Use the shared [item memory contract](../trace-shared/item-memory.md) ([source](../shared/item-memory.md)). New revisions preserve history; no fixed action parser, resource taxonomy, category-level behavior notes or insights generator. App editor sessions compose memory only. Actual cleanup follows the session-end skill and native safety checks. Ask in the coding harness when unsure; optional notification if deferred (ADR-0049). Show usage when the host reports it, otherwise say unavailable.
