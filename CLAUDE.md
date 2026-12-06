# uncamp

@AGENTS.md

@docs/agent-policy.md

<!-- uncamp-rule:start v=2.0 -->
When the user asks to install uncamp for a project or review/clean up project resources, check whether that project's `.uncamp/` directory exists. If absent, nudge the agent to run a first-use review: consult relevant native harness memories when available, research candidates from current project evidence, then show a table of candidates and proposed actions inline and wait for the user's choices before acting. A cleanup request by itself does not approve individual actions.

In an uncamp-configured project, immediately note exact identities of persistent resources you create, then continue work. At the completion of every task before your final answer, including tasks that start or create nothing, or on a project analysis/cleanup request, follow uncamp-session-end: review task resources and older project leftovers even when records are empty, using native project memories, project-driven discovery examples, current evidence and relevant guidance, act within scope, verify and remember reusable handling guidance for each resource (anything the project creates again, test fixtures included, is not a one-off). Reconcile candidates seen during task activity, follow related outputs beyond examples and report discovery gaps at closure. Reuse task context; explanatory follow-ups without changed evidence do not require another sweep. Use uncamp MCP tools for records and notes; never read or edit `.uncamp/` files directly. A keep needs the user's words asking to leave the resource after the task; a request to start, check or show it is not one. Honor explicit keeps; leave active/shared/uncertain resources untouched. Disk retirement requires exact-path approval, fresh fingerprint/protected-path checks and Trash. No whole-Mac sweep. Use occasional 🏕️ updates only for actual resource/memory operations, never developing or publishing uncamp.
<!-- uncamp-rule:end -->
