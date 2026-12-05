# Task completion

Operational results live with noted resources in `.uncamp/sessions/<session-id>.json`. There are no separate cleanup event schemas or outcome logs.

`uncamp_stop_workload` and `uncamp_move_to_trash` verify and record their own results automatically. Native project actions use `uncamp_report_completion` with the resource ID, handled/unresolved status and current verification evidence. Noted process state is rechecked by uncamp.

`uncamp_finish_session` refuses missing decisions, unresolved results, missing native evidence and process states that contradict the decision. A replacement PID is never signalled. The agent reports blockers without inventing success or a keep. A reviewed closure also requires every decided resource to link the note holding its reusable handling guidance, read or written in this task (the decision stores the note hash), or a `no_guidance_reason`. Irreversible native actions store the user's approval.

Reusable procedures belong in [plain project memory](item-memory.md); approval for the exact disk action is still required. See [MCP interface](mcp-interface.md).

Registration may remain undecided during work. At task end the agent reconciles its commands, actions and project changes with the inventory, accounts for changed task context and consults relevant memory. Unresolved evidence may be reported before a decision exists; it still blocks closure. This record neither discovers omitted resources nor replaces harness task history.

A researched leftover from an earlier session, another agent or manual work is noted under its current identity in the reviewing task. Optional previous-session discovery is read-only; it neither transfers decisions nor marks prior sessions complete. Completion concerns this task's handled or unresolved inventory, not a guarantee of project-wide discovery.
