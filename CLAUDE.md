# uncamp

@AGENTS.md

@docs/agent-policy.md

<!-- uncamp-rule:start v=2.0 -->
If your work starts something that keeps running or keeps holding CPU, memory, or disk after its command (for example a server or preview, even for a quick check), note its exact identity with uncamp MCP right after launch and continue the task; routine decisions and cleanup can wait; before your final answer, follow the uncamp-session-end skill: use uncamp_get_status to reconcile task-created resources with task history and current context, consult relevant memory, decide, act and verify, including for side steps. Never assume a keep.
<!-- uncamp-rule:end -->
