# Trace

@AGENTS.md

@docs/agent-policy.md

<!-- trace-rule:start v=2.0 -->
In Trace-configured projects: at task completion (not on interim or status replies), use the Trace session-end skill to review persistent resources the task created or changed against project docs and their native lifecycles. Resources present in the task baseline are not task-owned; leave them alone unless the user explicitly directs that exact change. SessionEnd hooks stop eligible processes only. If no exact Item / Actions entry covers a resource, use the Trace memory-writer skill after a verified action to add the project-specific procedure and a separate outcome. Record long-running processes with `tracectl note-workload --session-id ID --file -` and `{"pid": PID}`; add `"keep": true` only when the user asks. Keep preferences live in Trace, not here.
<!-- trace-rule:end -->
