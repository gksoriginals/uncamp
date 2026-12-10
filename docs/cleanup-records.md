# Task completion

Operational results live with noted resources in `.uncamp/sessions/<session-id>.json`. There are no separate cleanup event schemas or outcome logs.

The agent performs project-native actions and calls `record_action_verification` with the resource ID, handled/unresolved status, verification method and current evidence. The MCP server records this report; it does not perform or independently observe project actions.

`finish_project_review` refuses missing decisions, unresolved results and missing verification evidence. A resource with a structured pending user question remains waiting while other handled resources can close. The question is visible to the parent through shared task state and later status/history; it never counts as a keep, approval or handled result. The agent reports blockers without inventing success or a keep. A reviewed closure also requires every decided resource to link the note holding its reusable handling guidance, read or written in this task (the decision stores the note hash), or a `no_guidance_reason`. Irreversible native actions store the user's approval.

Reusable procedures belong in [plain project memory](item-memory.md); approval for the exact disk action is still required. See [MCP interface](mcp-interface.md).

Registration may remain undecided during work. At task end the agent reconciles its commands, actions and project changes with the inventory, accounts for changed task context and consults relevant memory. Unresolved evidence may be reported before a decision exists; it still blocks closure. This record neither discovers omitted resources nor replaces harness task history.

A researched leftover from an earlier session, another agent or manual work is noted under its current identity in the reviewing task. Optional previous-session discovery is read-only; it neither transfers decisions nor marks prior sessions complete. Completion concerns this task's handled or unresolved inventory, not a guarantee of project-wide discovery.
