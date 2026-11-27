---
name: trace
description: Show or discuss the project's Item / Actions table with /trace, inspect an item's full memory, and compose revised instructions with the user.
---

# Trace Item / Actions

Use Trace's MCP tools for all Trace Item / Actions reads and writes. Do not read Trace internals (`.trace/`, `~/.*/skills/trace_runtime`) or use a second interface for Trace memory.
Workloads and keep requests: see the session-end skill (`trace_note_workload`, `keep=true` only on explicit request).
Call `trace_get_project_guidance` with the project path and a description of the resource and current situation. Review every returned candidate's situation, scope, conditions, rechecks and evidence; the tool does not decide which one applies. A no-match result means continue from project sources and current evidence.
When a user correction or verified project learning changes guidance, use `trace_record_project_guidance`. Pass the `event_id` from retrieval as `base_event_id` when revising an existing item. For a verified action that has already happened, use `trace_record_verified_outcome`; it records the receipt and never performs the action.
Trace MCP is required for Item / Actions access. If a required MCP tool is unavailable, report that Trace memory access is unavailable; do not switch to the CLI or another memory store. A no-match result is a search miss: use project sources and current evidence with your own reasoning. An instruction edit or outcome record does not run cleanup.
Honor project opt-out and the shared state of linked worktrees.
