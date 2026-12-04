---
name: uncamp-hygienic-setup
description: Inspect project setup and resource effects, use documented improvements, and record reusable decisions.
---

# uncamp hygienic setup

Use before setup, builds, installs, environments or other resource-producing work. Work from the configured project root. Use uncamp MCP for project context, preferences, memory and the few mechanics it provides.

- Read preferences and the project memory catalogue (`uncamp_get_project_guidance`); honor suppressions.
- Find affected resources from project context and the project's own tools. Research unfamiliar resources yourself: exact identity and scope, purpose, consumers, source of truth, recreation risk and native lifecycle. Reason from these principles, not from a list of resource types.
- Prefer authorized setup changes that make repeat work cheaper. Verify their effects. When a setup decision is reusable, record it in memory with `uncamp_record_project_guidance`.
- For anything that keeps running or keeps holding CPU, memory or disk, follow the uncamp-session-end skill: note it, decide its end-of-task outcome from memory or your own investigation, and follow that decision before the final answer. Never assume a keep. Leave pre-existing resources alone unless the user directs that exact change. No whole-Mac scans.
- Research supports a recommendation, not permission. Remove anything on disk only after the user explicitly approves the exact path, using `uncamp_move_to_trash`; never delete permanently. In `record_only`, report "Would retire" and take no disk action.
- If a required uncamp MCP tool is unavailable, report the integration failure.

Do not read uncamp runtime internals. Leave unconfigured or opted-out projects alone. Linked worktrees share the primary project's uncamp state.
