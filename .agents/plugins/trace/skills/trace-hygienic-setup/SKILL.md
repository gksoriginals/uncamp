---
name: trace-hygienic-setup
description: Inspect project setup and resource effects, use documented improvements, and record reusable decisions.
---

# Trace hygienic setup

Use before setup, builds, installs, environments, or other resource-producing work. Run project-local `tracectl brief` and use its SessionStart ID. Use `tracectl formats <topic>` for JSON; keep inputs in `.trace/tmp`.

- Read project preferences and walk locked Item / Actions. Honor suppressions.
- Find affected resources using project context and your available tools. For an unfamiliar resource, research exact scope and identity, purpose, consumers, recreation cost, source of truth, and documented native lifecycle. Do not rely on a fixed kind/action list.
- Prefer authorized setup changes that make repeat work cheaper. Verify effects and record observed evidence. Use `tracectl setup-change-cue` when a setup edit needs review.
- Note long-lived processes with `tracectl note-workload` and its PID. The SessionEnd hook handles eligible processes only; retain the identity and native lifecycle of other resources so you can review them before finishing.
- Record researched, verified reusable procedures in project Item / Actions with sources, exact scope, conditions and evidence. Reuse while they apply; reopen on conflict.
- Disk Trash needs consent or exact path-and-fingerprint approval plus a fresh recheck. `record_only` forbids disk and tool-native removal.

Do not read Trace internals. Leave unconfigured or opted-out projects alone. Linked worktrees share the primary checkout's Trace state.
