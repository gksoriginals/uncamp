---
name: trace-session-end
description: Restore the project idle baseline, retire evidence-backed obsolete resources, and record outcomes safely.
---

# Trace session end

At task completion (not interim/status replies), review task-created or changed resources against project docs and Item / Actions. Resources present in the task baseline are not task-owned; leave them alone unless the user explicitly directs that exact change. No whole-Mac scan; diffs are incomplete.

When the user explicitly directs a change to a pre-existing resource, establish exact identity/scope, purpose, supersession, current and cross-project consumers, source-of-truth/recreation risk, conditions and documented native lifecycle before acting. Research supports a recommendation, not permission. If evidence is incomplete or conflicting, leave it untouched and report what is unknown. Honor current mode, keeps, suppressions and protected paths.

SessionEnd handles eligible session-owned processes only. Note long-lived processes with `trace_note_workload` and the PID; set `keep=true` only on explicit request.

Use `trace_review_project`, then read the `trace_get_project_guidance` catalogue and fetch the items that concern each resource the task touched. Recheck scope and conditions against project docs and current evidence; where no item covers a resource, use project sources and your own reasoning. Trace MCP is required for all agent-facing Trace operations; if a required MCP tool is unavailable, report the integration failure and do not substitute the CLI or another memory store. Record scoped lifecycle evidence/decision and every verified action through `trace_record_project_guidance` or `trace_record_verified_outcome`. Host lifecycle hooks handle session start/end outside agent MCP calls. Unknown impact stays unknown.

Filesystem retirement requires project scope, exact target, protected-path and fresh fingerprint checks, and macOS Trash. Never permanently delete or empty Trash. In `default`, enact only after the user explicitly says yes to the exact action; research alone is not permission. In `record_only`, preview it without acting only when the user explicitly directed the exact pre-existing change. Eligible session-owned processes still stop at SessionEnd unless kept. Leave unconfigured/opted-out projects alone.
