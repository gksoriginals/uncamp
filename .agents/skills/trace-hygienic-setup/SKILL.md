---
name: trace-hygienic-setup
description: Inspect project setup and resource effects, use documented improvements, and record reusable decisions.
---

# Trace hygienic setup

Use before setup, builds, installs, environments or other resource-producing work. Start the agent in the configured project root when possible so SessionStart captures the right baseline; an unconfigured parent can cause a late, partial baseline. Use project-local `tracectl brief` and its SessionStart ID; use `formats <topic>` and keep inputs in `.trace/tmp`.

- Read preferences and locked Item / Actions; honor suppressions.
- Find affected resources from project context and available tools. Research unfamiliar resources: exact identity/scope, purpose, consumers, source of truth, recreation risk and native lifecycle. Do not use fixed kind/action lists.
- Prefer authorized setup changes that make repeat work cheaper. Verify effects and record evidence. Use `tracectl setup-change-cue` when a setup edit needs review.
- Note long-lived processes with `tracectl note-workload` and PID. At task completion (not interim/status replies), review task-created/changed resources and relevant project-known baseline resources. Baseline presence is not an exemption from researched obsolete review. Keep scope bounded; do not scan the whole Mac. SessionEnd handles eligible session-owned processes only.
- Record scoped procedures, sources, conditions, supersession and consumers in Item / Actions. Reopen on conflict. Retire an exact resource only when current user instruction or evidence establishes the lifecycle; otherwise leave it untouched and report uncertainty.
- Files go to macOS Trash after protection and fresh fingerprint checks; never permanently delete. `record_only` blocks disk/tool-native retirement, but eligible session-owned processes still stop through SessionEnd.

Do not read Trace runtime internals. Leave unconfigured or opted-out projects alone. Linked worktrees share the primary project's Trace state.
