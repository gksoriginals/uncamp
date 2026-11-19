---
name: trace-hygienic-setup
description: Prevent avoidable project-work storage during builds, installs, environments, caches, models and data work. Read item instructions and record meaningful changes.
---

# Trace — hygienic setup

Read the project's current item instructions and relevant history before storage-producing work. Follow the user's current task; use the harness's judgment to investigate consumers, reuse suitable resources and research unfamiliar management practices. Memory is useful context, not a reason to obstruct requested work.

Honor explicit user instructions within their scope and conditions, including approved recurring replacement/cleanup behavior. Ask when approval is absent or consequential uncertainty remains. Do not invent consent from a familiar operation or past outcome.

Create or revise the item's plain-language instruction when work establishes or changes how **project-work storage** should be handled. Keep the detailed caveats and evidence, and a concise action for the shared Item / Actions table. Do not invent Home rows for Trace product/runtime plumbing (host skills, installed app, agent wiring) unless this task is explicitly about that install. Record actual setup changes and outcomes through the memory writer. Resolve leftovers before ending the task or persist the unresolved choice for the app; do not wait for a hook.

When creating a linked git worktree, compare lockfile hashes with the primary checkout before installing dependencies. Prefer a shared store or APFS clone (`cp -c`); never symlink `node_modules`. Ask first. Record dependencies with `can_go_when` tied to worktree removal.

Read [item memory](../trace-shared/item-memory.md) in an installed host, or [source contract](../shared/item-memory.md) here. Safety: no permanent deletion, respect never-touch paths, and recheck identity at action time. Honor `.trace/preferences.json` (Discovery never Trashes; skip suppressed items). Never treat `.trace/` state as disposable storage. New installations and cleanup need explicit user authorization; existing scoped authorization does not require another question.
