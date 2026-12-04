---
name: trace
description: Manage Trace for the current project, including setup, project memory, clearing project memories, or removing Trace from the project.
---

# Trace project workflow

Use Trace MCP for every Trace project operation. Do not read `.trace/` or Trace runtime internals, and do not use another memory store as a fallback. If a required tool is missing, report a Trace integration failure and stop the Trace operation. Repair the integration by running `python3 scripts/setup.py install` from the Trace source.

## Set up this project

When the user asks to connect or set up Trace for this project:

1. Establish the current project root from the coding agent's workspace context and verify it is the intended repository.
2. Identify the current host from your own runtime (Codex, Cursor, or Claude Code). Do not guess a different host.
3. Call `trace_setup_project` with the exact root and host. Setup is idempotent and configures this project only; global agent/plugin installation is handled by `python3 scripts/setup.py install` from the Trace source.
4. Review the project with `trace_review_project` and inspect current source and project documentation with native read tools. Record Item / Actions guidance only when the repository provides reusable, evidence-backed instructions; do not invent a resource or action to make the project look populated.
5. Report the project path, completed integration, and any guidance recorded. A project with no reusable guidance is a valid empty state.

In Codex, invoke this skill as `$trace setup` or ask Codex to set up Trace. `/trace` opens the slash-command picker; it is not how Codex invokes this skill. Other hosts use their native skill invocation syntax.

## View project memory

For Item / Actions, call `trace_get_project_guidance` with the current project path to read the catalogue of every current item and the situations it covers. Decide which items apply to the task, then call it again with those `item_ids` for the full recommendations. Verify situation, scope, conditions, rechecks, and current project evidence before relying on one. An empty catalogue means no guidance yet; use project sources and your own reasoning.

For recent outcomes, use `trace_review_project`. For session or workload questions, use `trace_get_session_status` and `trace_note_workload`. For preferences, use `trace_get_project_preferences` and `trace_update_project_preferences`.

For a resource you started, record its end-of-task decision (and any user correction of it) with `trace_record_resource_decision`. When other verified project learning changes guidance, use `trace_record_project_guidance`; when the user stated it, add their words as a source starting with `user:`. Pass the retrieved `event_id` as `base_event_id` when revising an existing item. For a completed, verified action, use `trace_record_verified_outcome`; it records the receipt and does not perform the action.

## Clear this project's memories

Only do this when the user explicitly asks to clear memories for this exact project. Call `trace_clear_project_memory` for the verified current project root. The tool moves only `.trace/memory` to macOS Trash. It preserves project setup, preferences, session history, global Trace records, and other projects. Report the Trash result. Do not clear broader Trace state unless the user names that scope.

## Remove Trace from this project

When the user asks to remove or disconnect Trace from the current project, call `trace_remove_project`. This removes Trace's project wiring and project registration but retains the project memory and session history so the user can reconnect later. Do not clear memories unless the user explicitly requests both operations.

## Safety and missing tools

Trace tools manage Trace setup and records, and provide two mechanics: `trace_stop_workload` for a noted process and `trace_move_to_trash` for an approved path. Other resource actions use the project's native tools. Guidance is advisory and never authorizes cleanup. Follow the hygienic-setup and session-end skills for resource work. If any required Trace MCP tool is unavailable, report an integration failure and do not switch to a CLI or another storage path.
