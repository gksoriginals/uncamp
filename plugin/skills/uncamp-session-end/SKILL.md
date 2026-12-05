---
name: uncamp-session-end
description: Before finishing work in an uncamp project, review current and older project resources and verify safe cleanup. Also use when asked to analyze or clean project resources, even if this task starts nothing.
---

# Review and clean project resources

During work, immediately capture the exact identity of anything you start or create that outlives its command with `uncamp_note_resource`: a readable name and PID, listening port, or exact native identity/location. Use the returned resource ID and one stable session ID. Keep registration lightweight and continue the task; routine decisions and cleanup can wait. Investigate earlier when it affects the task or safety. Keep task context in the harness, not a duplicated transcript.

Before the final answer, reconcile task commands, tool actions, project changes and current context with `uncamp_get_status`, using `include_previous_sessions: true`. Also review other project resources using project configuration, documentation and project-scoped native inventories. Include leftovers from earlier sessions, other agents and manual work even when this task created nothing. Previous sessions and memory are discovery clues, not a complete inventory, current identity, proof of disuse or permission to act. Never read `.uncamp/` directly or sweep the whole Mac.

For an explicit request to analyze project resources, do that review directly; do not wait for the task to start something. Respect assessment-only requests: research and propose without executing cleanup. A general cleanup request authorizes investigation and supported non-disk lifecycle actions within that project; it does not approve retiring arbitrary paths or override explicit keeps. Respect any narrower scope the user gives.

For each candidate, establish its exact current identity, relationship to this project, purpose, current consumers, pending work, recreation/data-loss risk and documented native lifecycle. Consider why it was created, how it was used and instructions or dependencies that changed during the task. A resource is not exempt just because it predates this session, but age, creator, location or absence of a keep instruction does not establish an action. Distinguish disposable leftovers from project deliverables, user work and data. Leave active, shared, unrelated, protected and uncertain resources untouched.

Refresh the memory catalogue with `uncamp_list_memory`, read relevant situations with `uncamp_read_memory` and recheck their identity, scope and conditions against current evidence. Honor applicable explicit keeps, including user-confirmed guidance and still-applicable user instructions visible in previous records. Never silently reinterpret an old keep as expired. Current explicit corrections can supersede it. If no guidance applies, investigate project sources, consumers and native documentation; uncamp does not match or choose for you.

Note eligible project cleanup candidates in the current session using their exact current identities, even if another session, agent or the user created them. Do not reuse an old resource ID or PID without fresh verification, adopt another session's decision, rewrite its records or signal a replacement process. For a project-related candidate whose lifecycle or consumers remain uncertain, note the known exact identity and call `uncamp_report_completion` with `status: unresolved` and the evidence, without inventing a decision. Report an identity gap in chat if no exact identity can be established; do not invent one. Unrelated resources are outside the cleanup inventory.

For supported actions, call `uncamp_record_decision`: `stop` for a process to stop, `handle` for the project's native action, or `keep` only with the user's explicit words asking to leave it after the task or an applicable user-confirmed note. Explain the basis from current project research and the whole task context. Keeps quote those words as `user_confirmation`; saved preferences also pass `memory_name`. A URL/status request or a request to show it running during work does not authorize keeping it afterwards. Revisit decisions if evidence changes.

Perform each authorized action before the final answer and verify its result. Prefer the project's native lifecycle. `uncamp_stop_workload` requires a stop-decided noted process, rechecks identity and records its result. For native actions, report current verification with `uncamp_report_completion`. An unclear attempt remains unresolved.

Disk retirement always requires explicit approval for the exact path, including for old leftovers, user-created items and a broad project cleanup request. Measure it with `uncamp_inspect_path`, then pass the fingerprint and approval to `uncamp_move_to_trash`; it records its verified result automatically. Protected paths and never-delete checks still apply. Do not bypass Trash or approval through a native cleanup command. Guidance and historical decisions never grant disk approval.

Call `uncamp_finish_session` after all noted resources are resolved, including keeps. Missing decisions, contradictory process state and unresolved resources block successful closure. Resolve what you can, leave uncertain resources untouched and explain blockers without claiming complete cleanup or inventing a keep. Summarize what was handled, explicitly kept, left unresolved and any inventory coverage gaps.

Save reusable researched procedures and lasting user preferences or corrections through the memory-writer skill; ordinary task decisions stay in the session. Preserve the user's actual words for lasting keeps. If MCP is unavailable, report the integration failure and use native project tools with the same identity, approval and verification safeguards; do not invent another memory store.

Without hooks, discovery and reconciliation depend on the agent. Closure checks only noted resources; it cannot prove the inventory is exhaustive or run a sweep after abrupt termination.

For visible activity updates, Markdown summaries, memory opening/editing and the temporary token footer, follow [presentation guidance](../uncamp/presentation.md). Reserve occasional 🏕️ updates for actual uncamp resource or memory operations, following that guidance.
