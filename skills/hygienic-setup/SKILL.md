---
name: trace-hygienic-setup
description: Prevent avoidable project-work storage during builds, installs, environments, caches, models and data work. Read item instructions and record meaningful changes.
---

# Trace — hygienic setup

Trace is an installed skill/plugin like any other: the coding agent decides **when** to use it (before builds/installs/environments/caches/containers/models/data work, when memory says so, or when the user asks). Opening the agent alone does not force a run. Hooks only enqueue hints; they never clean up or start this skill.

**Configured projects only:** resolve `shared.project_root.trace_project_root(cwd)` first (linked worktrees → primary). Then if `shared.project_scope.skills_may_act(project_root)` is false, stop — do not create `.trace/` or write Item / Actions on unconfigured repos.

## Find, then decide, then enact

1. **Find:** Look for Trace-relevant project-work storage that this task may create, reuse, or supersede—builds, caches, containers, images, apps/bundles, environments, worktrees, models, data, and similar—**and** for work this agent is about to repeat expensively when a cheaper re-run would do (attention/cost hygiene, not disk-only). Use the harness’s **own tools and project memories** (not only Trace `.trace/memory`). Check inside the project tree **and** evidenced related stores outside it when the task implies them. Do not run a blind full-disk crawl; do not treat age or names as proof an item is disposable. Skip suppressed items; never treat `.trace/` (or Trace Application Support) as disposable storage.
2. **Decide:** For each important item found (or about to be created), and when mode is Full also for **every** current Item / Action that this task may touch, lock the **outcome** needed—reuse, leave alone, ask, make a future pass cheap, or record a clear action. If there is **no usable kind/path memory**, research the class, review this repo and evidence, then write and **lock** a kind-scoped instruction (ADR-0047); follow locked instructions until conflict. Honor explicit user instructions within scope and conditions. Ask when approval is absent or consequential uncertainty remains. Do not invent consent from a familiar operation or past outcome. Trace states what/why; do not prescribe a fixed mechanism (ADR-0054).
3. **Enact:** Do the decided thing the way **this** coding agent and **this** codebase normally would—use whatever host capabilities fit meaningfully; do not follow a Trace-hardcoded mechanism or UX surface. Trace supplies short, clear outcomes; the harness chooses presentation among the UX options it has. Record durable policy in Item / Actions via the memory writer (`decision_reasoning` on each new/revised `item_instruction`). Do not invent Home rows for Trace product/runtime plumbing unless this task is explicitly about that install.

If `.trace/reconcile-hint.json` is pending (Discovery → Full), run the session-end Full walk of every Item / Action first, then consume the hint. Mode flip is not Trash consent.

Follow the user’s current task; memory is context, not a gate on requested work. Resolve leftovers before ending the task; ask in the coding harness when unsure (deferred notes only if the user postpones). Do not wait for a hook.

When creating a linked git worktree, compare lockfile hashes with the primary checkout before installing dependencies. Prefer a shared store or APFS clone (`cp -c`); never symlink `node_modules`. Ask first. Record dependencies with `can_go_when` tied to worktree removal.

Read [item memory](../trace-shared/item-memory.md) in an installed host, or [source contract](../shared/item-memory.md) here. Safety: no permanent deletion, respect never-touch paths, and recheck identity at action time. Honor `.trace/preferences.json` (Discovery never Trashes; skip suppressed items). New installations and cleanup need explicit user authorization; existing scoped authorization does not require another question.
