---
name: trace-hygienic-setup
description: When project setup, builds, tests, services or environments are created or changed, nudge the coding-agent harness to inspect resource efficiency, research evidence-backed improvements, act with the user's authorization, and record what to do next. No continuous monitoring.
---

# Trace — hygienic setup

Trace is an installed skill/plugin like any other: the coding agent decides **when** to use it (before or during project setup, builds, tests, services, environments, containers, simulators, models or data work; when memory says so; or when the user asks). Opening the agent alone does not force a run. Hooks only enqueue hints; they never clean up, monitor resources or start this skill.

**Configured projects only:** resolve `shared.project_root.trace_project_root(cwd)` first (linked worktrees → primary). Then if `shared.project_scope.skills_may_act(project_root)` is false, stop — do not create `.trace/` or write Item / Actions on unconfigured repos.

## Find, then decide, then enact

1. **Find:** Look for Trace-relevant project-work resources this task may create, reuse or supersede: stored artifacts, active workloads and setup choices that affect local resource use. When the table is empty or SessionStart asks for a first inventory, inspect relevant existing project resources. Stacks differ; do not wait for a Trace-prescribed folder list or discovery command. Also watch for work this agent is about to repeat expensively when a cheaper re-run would do (attention/cost hygiene, not disk-only). Use the harness’s **own tools and project memories** (not only Trace `.trace/memory`). Check inside the project tree **and** evidenced related stores outside it when the task implies them. Do not run a blind full-disk crawl; do not treat age or names as proof an item is disposable. Skip suppressed items; never treat `.trace/` (or Trace Application Support) as disposable storage.
2. **Decide:** For each important item found (or about to be created), lock the **outcome** needed—reuse, leave alone, ask, make a future pass cheap, or record a clear action. **Recording what you find or create as Item / Actions is required** — mode is never “do nothing,” and first inventory is not “only if this edit created a resource.” If there is **no usable kind/path memory**, research the class, review this repo and evidence, then write and **lock** a scoped instruction (ADR-0047). Ask when approval is absent. Trace states what/why; do not prescribe a fixed mechanism (ADR-0054).
3. **Enact:** Do the decided thing the way **this** coding agent normally would. Before finishing, **record** every new or newly noticed project resource/setup change via the memory writer (`decision_reasoning` on each new/revised `item_instruction`). `record_only` never stops or removes resources; in `default`, stop/removal still requires the harness's user authorization, current-use checks and an exact target recheck.

## Project setup and resource efficiency

When setup or repeated project work is relevant, inspect the actual project instructions, scripts, manifests and task/hook configuration that create or keep resources alive. Use the coding harness's existing tools to research unfamiliar behavior. Look for evidenced causes such as duplicate services, unnecessary polling, a persistent watcher after its task, repeated full rebuilds, oversized generated work or a setup that starts more services than the project needs. Do not assume a process, dependency or cache is wasteful from its name or age.

For each supported finding, record the affected resource/dimension, evidence and scope, uncertainty, current consumers, recovery/recreation path, and a plain-language action. Use a one-time command or code/config change when it solves the current problem. If the work recurs and the harness has an appropriate task or hook, recommend or set up a repeatable action that fits the host and project. Hooks must remain enqueue-only. Do not add a monitor, daemon, LaunchAgent, timer, periodic sampler or background polling loop. Any one-off CPU, memory, temperature or energy observation must be task-scoped, use an available harness tool, and be labeled with its actual scope; do not present it as an ongoing system reading.

The agent may make a project setup/code/script change when the user's current request authorizes it or after asking in the coding harness. Classify the change's development-only, shared and production reach from evidence; do not assume a local file is development-only. Follow the repository's required review and verification. If there is a useful change but no authorization, explain the evidence and proposed change in the harness and record the decision that is still needed. Do not install a tool or add recurring automation just to obtain a measurement.

When this agent itself changes a setup file that can alter project resource use, queue a follow-up cue with `tracectl setup-change-cue --project-root <root> --path <project-relative-path> --session-id <current-session-id>` (or the installed helper script). Call it only for an observed setup edit; it records the path and session metadata, never file contents, and does no inspection or action. Continue the current review and record the evidence-backed Item / Actions now; the cue ensures a later session also sees the setup change.

If `.trace/reconcile-hint.json` is pending (`record_only` → `default`), run the session-end walk of every Item / Action first, then consume the hint. Mode flip is not Trash consent.

Follow the user’s current task; memory is context, not a gate on requested work. Resolve leftovers before ending the task; ask in the coding harness when unsure (deferred notes only if the user postpones). Do not wait for a hook.

When creating a linked git worktree, compare lockfile hashes with the primary checkout before installing dependencies. Prefer a shared package store or APFS clone (`cp -c`). A `node_modules` symlink can work when lockfiles match, the package manager and tools resolve it correctly, and shared-store ownership/lifecycle are understood; avoid it when it obscures reproducibility or who may update the tree. Ask first. Record dependencies with `can_go_when` tied to worktree removal.

Read [item memory](../trace-shared/item-memory.md) in an installed host, or [source contract](../shared/item-memory.md) here. Safety: no permanent deletion, respect never-touch paths, and recheck identity at action time. Honor `.trace/preferences.json` (`record_only` never Trashes; `default` uses harness consent; skip suppressed items). New installations and cleanup need explicit user authorization; existing scoped authorization does not require another question.
