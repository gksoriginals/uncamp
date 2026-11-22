---
name: trace-hygienic-setup
description: Prevent avoidable project-work storage during builds, installs, environments, caches, models and data work. Read item instructions and record meaningful changes.
---

# Trace — hygienic setup

Trace is an installed skill/plugin like any other: the coding agent decides **when** to use it (before builds/installs/environments/caches/containers/models/data work, when memory says so, or when the user asks). Opening the agent alone does not force a run. Hooks only enqueue hints; they never clean up or start this skill.

**Configured projects only:** resolve `shared.project_root.trace_project_root(cwd)` first (linked worktrees → primary). Then if `shared.project_scope.skills_may_act(project_root)` is false, stop — do not create `.trace/` or write Item / Actions on unconfigured repos.

## Find, then decide, then enact

1. **Find:** Look for Trace-relevant project-work storage that this task may create, reuse, or supersede—and, when the table is empty or SessionStart asks for a first inventory, **existing** storage already on disk for this project. Stacks differ; do not wait for a Trace-prescribed folder list. Also watch for work this agent is about to repeat expensively when a cheaper re-run would do (attention/cost hygiene, not disk-only). Use the harness’s **own tools and project memories** (not only Trace `.trace/memory`). Check inside the project tree **and** evidenced related stores outside it when the task implies them. Do not run a blind full-disk crawl; do not treat age or names as proof an item is disposable. Skip suppressed items; never treat `.trace/` (or Trace Application Support) as disposable storage.
2. **Decide:** For each important item found (or about to be created), lock the **outcome** needed—reuse, leave alone, ask, make a future pass cheap, or record a clear action. **Recording what you find or create as Item / Actions is required** — mode is never “do nothing,” and first inventory is not “only if this edit created storage.” If there is **no usable kind/path memory**, research the class, review this repo and evidence, then write and **lock** a kind-scoped instruction (ADR-0047). Ask when approval is absent. Trace states what/why; do not prescribe a fixed mechanism (ADR-0054).
3. **Enact:** Do the decided thing the way **this** coding agent normally would. Before finishing, **record** every new or newly noticed environment/cache/build path via the memory writer (`decision_reasoning` on each new/revised `item_instruction`). `record_only` never Trashes; `default` may remove only with harness ask or exact path+fingerprint.

If `.trace/reconcile-hint.json` is pending (`record_only` → `default`), run the session-end walk of every Item / Action first, then consume the hint. Mode flip is not Trash consent.

Follow the user’s current task; memory is context, not a gate on requested work. Resolve leftovers before ending the task; ask in the coding harness when unsure (deferred notes only if the user postpones). Do not wait for a hook.

When creating a linked git worktree, research how this project stores dependencies and whether a share or clone is safe before installing them. Compare evidence such as lockfiles with the primary checkout. Ask before sharing or replacing a dependency store. Record that store with `can_go_when` tied to worktree removal. A familiar directory name or one copy command is not the decision.

Read [item memory](../trace-shared/item-memory.md) in an installed host, or [source contract](../shared/item-memory.md) here. Safety: no permanent deletion, respect never-touch paths, and recheck identity at action time. Honor `.trace/preferences.json` (`record_only` never Trashes; `default` uses harness consent; skip suppressed items). New installations and cleanup need explicit user authorization; existing scoped authorization does not require another question.
