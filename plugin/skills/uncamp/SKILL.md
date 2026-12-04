---
name: uncamp
description: Manage uncamp for the current project, including setup, showing, editing or forgetting what uncamp remembers, clearing project memories, or removing uncamp from the project.
---

# uncamp project workflow

Use uncamp MCP for every uncamp project operation. Do not read `.uncamp/` or uncamp runtime internals, and do not use another memory store as a fallback. If a required tool is missing, report a uncamp integration failure and stop the uncamp operation. Repair the integration by running `npx uncamp install` (or `node dist/cli.js install` from the uncamp source).

## Set up this project

When the user asks to connect or set up uncamp for this project:

1. Establish the current project root from the coding agent's workspace context and verify it is the intended repository.
2. Identify the current host from your own runtime (Codex, Cursor, or Claude Code). Do not guess a different host.
3. Call `uncamp_setup_project` with the exact root and host. Setup is idempotent and configures this project only; global agent/plugin installation is handled by `npx uncamp install`.
4. Review the project with `uncamp_review_project` and inspect current source and project documentation with native read tools. Record Item / Actions guidance only when the repository provides reusable, evidence-backed instructions; do not invent a resource or action to make the project look populated.
5. Report the project path, completed integration, and any guidance recorded. A project with no reusable guidance is a valid empty state.

In Codex, invoke this skill as `$uncamp setup` or ask Codex to set up uncamp. `/uncamp` opens the slash-command picker; it is not how Codex invokes this skill. Other hosts use their native skill invocation syntax.

## View project memory

For Item / Actions, call `uncamp_get_project_guidance` with the current project path to read the catalogue of every current item and the situations it covers. Decide which items apply to the task, then call it again with those `item_ids` for the full recommendations. Verify situation, scope, conditions, rechecks, and current project evidence before relying on one. An empty catalogue means no guidance yet; use project sources and your own reasoning.

For recent outcomes, use `uncamp_review_project`. For session or workload questions, use `uncamp_get_session_status` and `uncamp_note_workload`. For preferences, use `uncamp_get_project_preferences` and `uncamp_update_project_preferences`.

For a resource you started, record its end-of-task decision (and any user correction of it) with `uncamp_record_resource_decision`. When other verified project learning changes guidance, use `uncamp_record_project_guidance`; when the user stated it, add their words as a source starting with `user:`. Pass the retrieved `event_id` as `base_event_id` when revising an existing item. For a completed, verified action, use `uncamp_record_verified_outcome`; it records the receipt and does not perform the action.

## Show, edit or forget a memory entry

When the user asks what uncamp remembers, call `uncamp_list_memory` and summarise the entries in plain words; use `uncamp_view_memory` with an entry's `id` when they want the detail. Reading is always fine.

Change or forget an entry only when the user asks for that change in this conversation. Their words are the authority: pass them as a source starting with `user:` (for example `user: forget the preview server note`). Without such words the tools refuse; do not write one on the user's behalf, and do not edit or forget memory to make your own decision easier.
- To change an entry, call `uncamp_view_memory` first, then `uncamp_edit_memory` with its current `event_id` as `base_event_id` and the full new recommendations. The old version stays in the entry's history.
- To forget an entry, call `uncamp_delete_memory` with its `id`. It moves the entry's notes to the Trash; tell the user they can restore them from there.
- If the user's request is ambiguous about which entry, list the entries and ask which one.

## Clear this project's memories

Only do this when the user explicitly asks to clear memories for this exact project. Call `uncamp_clear_project_memory` for the verified current project root. The tool moves only `.uncamp/memory` to macOS Trash. It preserves project setup, preferences, session history, global uncamp records, and other projects. Report the Trash result. Do not clear broader uncamp state unless the user names that scope.

## Remove uncamp from this project

When the user asks to remove or disconnect uncamp from the current project, call `uncamp_remove_project`. This removes uncamp's project wiring and project registration but retains the project memory and session history so the user can reconnect later. Do not clear memories unless the user explicitly requests both operations.

## Safety and missing tools

uncamp tools manage uncamp setup and records, and provide two mechanics: `uncamp_stop_workload` for a noted process and `uncamp_move_to_trash` for an approved path. Other resource actions use the project's native tools. Guidance is advisory and never authorizes cleanup. Follow the hygienic-setup and session-end skills for resource work. If any required uncamp MCP tool is unavailable, report an integration failure and do not switch to a CLI or another storage path.
