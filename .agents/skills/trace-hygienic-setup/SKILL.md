---
name: trace-hygienic-setup
description: Inspect project setup and resource effects, use documented improvements, and record reusable decisions.
---

# Trace hygienic setup

Use before setup, builds, installs, environments, or other resource-producing work. Run project-local `tracectl brief` and use its SessionStart ID. Use `tracectl formats <topic>` for JSON; keep inputs in `.trace/tmp`.

- Read project preferences and walk locked Item / Actions. Honor suppressions.
- Find affected resources using project context and your available tools. For an unfamiliar resource, research exact scope and identity, purpose, consumers, recreation cost, source of truth, and documented native lifecycle. Do not rely on a fixed kind/action list.
- Prefer authorized setup changes that make repeat work cheaper. Verify effects and record observed evidence. Use `tracectl setup-change-cue` when a setup edit needs review.
- Note long-lived processes with `tracectl note-workload` and its PID. At task completion (not on an interim or status reply), review resources that task created or changed. The SessionEnd hook handles eligible processes only; resources present in the task baseline are not task-owned and stay unchanged unless the user directs otherwise. Retain the identity and native lifecycle of other resources so you can review them at the task boundary.
- Record researched, verified reusable procedures in project Item / Actions with sources, exact scope, conditions and evidence. When setup supersedes an existing resource, record the replacement relationship and its evidence while it is clear. Reuse while conditions apply; reopen on conflict.
- Disk Trash needs consent or exact path-and-fingerprint approval plus a fresh recheck. `record_only` forbids disk and tool-native removal.

Do not read Trace internals. Leave unconfigured or opted-out projects alone. Linked worktrees share the primary checkout's Trace state.
