---
name: trace-hygienic-setup
description: Inspect project setup and resource effects, use documented improvements, and record reusable decisions.
---

# Trace hygienic setup

Use before setup, builds, installs, environments or other resource-producing work. Start the agent in the configured project root when possible so SessionStart captures the right baseline; an unconfigured parent can cause a late, partial baseline. Use Trace MCP for project/session status and project review; the host lifecycle hook records SessionStart.

- Read preferences and locked Item / Actions; honor suppressions.
- Find affected resources from project context and available tools. Research unfamiliar resources: exact identity/scope, purpose, consumers, source of truth, recreation risk and native lifecycle. Do not use fixed kind/action lists.
- Prefer authorized setup changes that make repeat work cheaper. Verify effects and record evidence. Use `trace_record_setup_change` when a setup edit needs review.
- Note long-lived processes with `trace_note_workload` and PID. At task end, review task-created/changed resources with `trace_review_project`; leave baseline items alone unless the user directs that exact change. No whole-Mac scans. SessionEnd handles eligible session-owned processes only.
- Trace MCP is required for agent-facing Trace operations. If a required tool is unavailable, report the integration failure; do not use `tracectl` as a fallback.
- Record scoped procedures, sources, conditions, supersession and consumers in Item / Actions. Reopen on conflict. Research supports a recommendation, not permission. Remove only after the user explicitly approves the exact action; otherwise leave it untouched and report uncertainty.
- Files go to Trash after protection and fresh fingerprint checks; never permanently delete. `record_only` previews complete, explicitly user-directed pre-existing changes without acting; eligible session-owned processes still stop through SessionEnd.

Do not read Trace runtime internals. Leave unconfigured or opted-out projects alone. Linked worktrees share the primary project's Trace state.
