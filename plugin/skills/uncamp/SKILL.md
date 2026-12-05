---
name: uncamp
description: Analyze or clean project resources, set up or remove uncamp, show or edit plain Markdown guidance, or forget requested memories safely.
---

# Manage uncamp and project resources

Use uncamp MCP for project operations. Establish the intended project from the workspace and the current harness from your runtime. `uncamp_setup_project` configures that project for `codex`, `claude` or `cursor`; global installation is `npx uncamp install`. Setup may validly leave memory empty. Opted-out projects remain untouched.

For “analyze the project resources and clean up” or an equivalent request, follow the session-end skill now, even if this task starts nothing. Review project configuration and native inventories as well as prior session hints; resources created by other agents or manual work are eligible only after current research establishes a safe lifecycle. An analysis-only request is not permission to execute cleanup. A broad cleanup request does not override keeps, active consumers or exact-path disk approval.

Read `uncamp_get_status` for project preferences and current session resources; use `include_previous_sessions: true` for project review, treating old records only as historical evidence. Use one stable session ID throughout a task. `uncamp_set_protected_paths` changes additional protected paths only when the user requests it; preserve unrelated protections.

For “show recorded resources” or the resources command, use the resources skill to return an inline table through `uncamp_get_status`. Do not open a panel or browser, and do not force a table during ordinary coding.

List memory with `uncamp_list_memory` and fetch relevant notes with `uncamp_read_memory`. Show the user the prose. Use the memory-writer skill to create or update reusable guidance and user corrections. Do not read `.uncamp/` directly or interpret runtime internals. Unsupported legacy files are left untouched; this version does not migrate or interpret them.

To forget a requested note, inspect its exact path with `uncamp_inspect_path` and move it with `uncamp_move_to_trash`, using the fingerprint and the user's approval. Revision snapshots live in the returned `revisions_path`; forgetting all history requires approving that exact directory too. Clearing all memories means approving the exact `.uncamp/memory` directory. Never expand the user's requested scope. Trash is the recovery path. Standalone moves close their own verified session; otherwise follow the returned reminder and finish when the task is resolved.

`uncamp_remove_project` removes project wiring and disables integration while preserving memory, preferences and sessions. Forget records only when explicitly requested.

Follow the hygienic-setup and session-end skills for resource work. uncamp provides identity-checked stops and approved Trash moves; the agent chooses native lifecycle actions and verifies their results. Missing MCP means report an integration failure and stop the uncamp operation; repair global integration with `npx uncamp install`. Do not substitute another memory store.

For visible activity updates, Markdown summaries, memory opening/editing and the temporary token footer, follow [presentation guidance](presentation.md). Reserve occasional 🏕️ updates for actual uncamp resource or memory operations, following that guidance.
