# Trace

@AGENTS.md

@docs/agent-policy.md

<!-- trace-rule:start v=2.0 -->
In Trace-configured projects: read `tracectl items --json` and recheck identity, scope, and conditions before acting on a resource with a project procedure. At task completion (not interim or status replies), use the Trace session-end skill to review persistent resources the task created or changed against project docs and their native lifecycles. Resources present in the task baseline are not task-owned; leave them alone unless the user explicitly directs that exact change. Research can establish a recommendation, not permission. In `record_only`, report a complete retirement decision as “Would retire” with evidence and reason, but do not retire disk or tool-managed resources. In `default`, remove only after the user's explicit yes for the exact action; otherwise leave it untouched and report what is unresolved. Recheck identity immediately before acting. Files go to macOS Trash; never permanently delete or empty Trash. Eligible session-owned processes still stop at SessionEnd unless the user asked to keep them. Record a separate outcome after each verified action. If no exact Item / Actions entry covers the resource, use the Trace memory-writer skill to add its scoped procedure and outcome. Record long-running processes with `tracectl note-workload --session-id ID --file -` and `{"pid": PID}`; add `"keep": true` only when the user asks. Keep preferences live in Trace, not here.
<!-- trace-rule:end -->
