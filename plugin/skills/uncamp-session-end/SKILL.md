---
name: uncamp-session-end
description: Use whenever work creates a resource that outlives its command, including a server or preview for a quick check. Note it immediately, decide its task-end lifecycle and verify completion before replying.
---

# Handle what your task starts

Immediately after launch or creation, call `uncamp_note_resource` with a readable name and the PID, listening port, or exact native identity/location. Use the returned resource ID and a stable session ID for later calls. Note only what this task started or what the user explicitly directed you to change; leave pre-existing, shared and uncertain resources untouched.

Read the returned memory catalogue. Fetch relevant notes with `uncamp_read_memory` and check the situation, identity, conditions and current evidence. If none applies, investigate project sources, consumers and the documented native lifecycle. uncamp does not match resources or decide for you.

Call `uncamp_record_decision`: `stop` for a process to stop, `handle` for a native lifecycle action, or `keep` only when the user explicitly asked for it to remain after the task, or a user-confirmed note says so. Explain the basis. A keep includes the user's actual words as `user_confirmation`; for a saved preference also pass `memory_name`. A URL/status request or a request to show it running during work does not authorize keeping it afterwards. Do not invent approval. Unresolved evidence means no action; report it with `uncamp_report_completion`, status `unresolved`.

Before your final answer, perform each authorized action. Prefer the project's native lifecycle. `uncamp_stop_workload` stops only a stop-decided noted process after fresh identity checks and records its result automatically. For a native action, verify the exact resource and report the evidence with `uncamp_report_completion`. Do not claim an unclear attempt succeeded.

Files may only go to Trash after explicit approval for the exact path. Measure it with `uncamp_inspect_path`, then pass its fingerprint and the user's approval to `uncamp_move_to_trash`. It records its result automatically. Guidance never grants that approval.

Call `uncamp_finish_session`. Missing decisions, live stop-decided processes and unresolved resources block successful closure. Resolve what you can; if blocked, leave uncertain resources untouched and tell the user what remains. Never invent a keep or completion to close the record. Mention intentionally kept resources in your reply.

When the user states a preference for future tasks or sessions (such as always leaving this resource running), save or revise its plain Markdown note with `uncamp_write_memory` before finishing, using the memory-writer skill. Recording a session decision alone does not remember that preference. Ordinary task-only decisions stay in the session. If MCP is unavailable, report the integration failure and use native project tools with the same identity, approval and verification safeguards.
