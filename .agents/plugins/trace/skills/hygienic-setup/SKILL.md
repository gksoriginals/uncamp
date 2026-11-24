---
name: trace-hygienic-setup
description: When project setup, builds, tests, services or environments are created or changed, nudge the coding-agent harness to inspect resource efficiency, research evidence-backed improvements, act with the user's authorization, and record what to do next. No continuous monitoring.
---

# Trace hygienic setup

Use before project setup, builds, installs, environments, or other resource-producing work.
Run the project-local `tracectl brief` from SessionStart. Use its exact session ID.
Do not read or explore Trace internals: `.trace/skills`, `.trace/hooks`, `.trace/bin`, `~/.*/skills/trace_runtime`, `.trace/sessions`, or `.trace/state`. For Trace context use only `tracectl brief`, `tracectl formats`, and `tracectl session-status`.
Start long-lived workloads in a dedicated process group with redirected stdio.
Use `tracectl formats <topic>` for input shapes and keep inputs and logs in `.trace/tmp`.
Never read `.trace/sessions` or `.trace/state` files; use `tracectl session-status` or `tracectl brief`.

- Read project preferences and walk locked Item / Actions. Honor suppressions.
- Find relevant project resources using the harness. For an unfamiliar resource, research its purpose, recreation cost, consumers and whether it is a source of truth.
- Prefer authorized setup changes that make repeat work cheaper. Check actual effects and record measured or observed evidence. Use `tracectl setup-change-cue` for setup edits that need review.
- Note long-lived workloads when you launch them. Record exact pid, pgid and start time with `tracectl note-workload`.
- Record decisions with the memory writer. If no table exists, do a scoped inventory during the first full pass.
- Use Trash only after the user agrees or exact path-and-fingerprint standing approval matches. Recheck identity and never-touch rules. In `record_only`, record findings without disk or tool-native removal.

Leave unconfigured or opted-out projects alone. Linked worktrees use the primary checkout's Trace state.
