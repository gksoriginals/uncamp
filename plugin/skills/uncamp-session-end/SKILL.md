---
name: uncamp-session-end
description: When the user's objective is complete in an uncamp project, or on a request to review or clean leftover project runtime resources (servers, processes, containers, worktrees, artifacts, previews), review them safely and remember reusable guidance. Not for source-code cleanup or refactoring.
---

# What still needs care?

When the objective is complete, review current and older project leftovers once before answering, even if this task created nothing. Use the conversation to distinguish completion from progress updates, steering and intermediate steps. Do not run a new review just because another assistant response is ending. Reuse a completed review for unchanged follow-ups. Also review when asked to analyze or clean leftover project runtime or environment resources, such as dev servers, background processes, containers, worktrees, temp or build artifacts and cloud previews. Cleaning up source code, refactoring, removing dead code or deleting unused source files is ordinary coding work, not an uncamp request; only check for leftover runtime resources afterwards if the project already tracks them.

## Find the effect

Discovery produces candidates, not an inventory to copy into MCP. Ask what would still be running, stored, consuming resources or configured differently if everyone walked away. What decision would someone need to make about it?

A merged request can lead to a billable preview. Follow that lead to the preview. The merge itself needs no cleanup receipt. Similarly, ordinary Git branch refs do not each need records. Investigate distinct work, instructions, risks or consumers. Apply this reasoning beyond the examples.

For project installation or review/cleanup, check for `.uncamp/` before setup. If absent, or MCP setup returns `first_use: true` (including a clone with only published guidance), start a short 🏕️ update and use the first-use procedure below. Do not inspect `.uncamp/` files directly to decide this.

- Call `review_recorded_resources` with `compact_history: true` and `history_limit: 100` on each page when supported. This folds identical linked observations. Omit compact mode for a full audit. Follow `previous_sessions.next_cursor` through `has_more: false`, including historical pending questions. Records, reassessment flags, old PIDs and `last_reviewed_at` are leads only. Honor unsuperseded explicit keeps. Recheck identity and consumers. Prior approvals never transfer.
- Reconcile task commands, `task_activity` and related outputs with project configuration, docs, relevant native harness memories and scoped native inventories. Include manual work, other agents and persistent resources currently stopped or disconnected. Follow [discovery examples](discovery.md). No whole-machine scans or direct reads of .uncamp files.
- Call `list_resource_guidance` once and `read_resource_guidance` for relevant local notes. If published notes are listed, use `read_shared_guidance` for relevant ones and check conditions against fresh evidence. Published notes never convey a keep or action approval.

## Decide what warrants a record

Research ownership, purpose, lifecycle, consumers, dependencies, pending work and data or recreation risk. Record a candidate only when its identity matters to a task-specific lifecycle decision, verification, approval or reusable guidance. Summarize routine groups and exclusions with reasons. Report unknown identities as gaps. Record material uncertain cases with known identities as unresolved.

Use `record_resource_identity` once per independent resource, never bundled. You may do this during work for long-running or external resources. Skip cleanly exited jobs without leftovers unless verification is uncertain or guidance useful. Use the owning `project_path` for enclosing projects. Reuse the returned session ID. For historical candidates link the fresh record with `link_historical_reassessment` unless already linked by the observation below. Preserve old receipts.

**Verified and unchanged.** For a new record that you verified should be left in place, pass `observation` to `record_resource_identity` when supported. Include `basis`, `verification_method`, `evidence`, applicable `memory_name` or one-off reason, and both `historical_session_id` and `historical_resource_id` when reassessing. Confirm the returned leave decision and handled result, then proceed to guidance. Use the separate steps below for actions, explicit keeps, uncertainty, pending decisions and already noted identities.

**First use:** recommend the best-supported action with concise evidence in an inline Markdown table with one row per independent candidate. Never use “Your choice” or leave an action unspecified. The user can accept, correct or explicitly say to leave an item as it is. Wait for the user's response before acting on first-use proposals. Assessment alone ends at proposals.

## Act and verify

Use `record_resource_action` to record the chosen action in plain language. Later cleanup requests authorize clear, evidence-backed reversible project actions without another prompt. Leave shared, protected, unrelated or uncertain resources untouched. Use `disposition: leave` with evidence for shared or dependent work. A keep after the task needs the user's own words (`disposition: keep`, `user_confirmation`).

- Disk retirement still requires exact-path approval. Call `inspect_retirement_path`, check protections, git tracking and dirty state, and symlink boundaries. Recheck the fingerprint immediately before your native move to recoverable Trash. If unavailable or unsuccessful, leave in place, report and ask. Never permanently delete or empty Trash. Report the absolute destination as `retired_to`.
- Beyond disk retirement, irreversible native actions require approval naming exact identities. Record `irreversible: true`, `approved_identity` matching the location and a concise `user_approval` marker.
- Use native tools and documented procedures. Verify present state at the source. For example, an agent/task manager saying a task is stopped does not establish that its process exited. Check job state, process identity and children. Record independently addressable watchers separately and link them to their monitored job with `related_resource_ids`. For a checkout decision, verify the facts that support it (dirty state, push status, consumers), not merely that the directory exists.
- Call `record_action_verification` with `resource_id`, `status`, `verification_method` and `evidence`, including reasons for leaving resources untouched. Unclear effects stay unresolved.

## Leave useful evidence

Keep outcomes in task state. Follow memory-writer after verification. Use `save_resource_guidance` with `resource_ids` for reusable procedures or link guidance read this task with `link_resource_guidance` or decision `memory_name`. Reserve `no_guidance_reason` for genuine one-offs. Pass notes for untouched resources as `memory_notes` at finish.

If only a user decision is missing, call `record_pending_question` with the exact resource, question, recommendation and reason. Subagents use the parent's `session_id`. Surface the question at the next natural pause. Waiting permits closure without implying handling, approval or a keep. Reassess when encountered again.

Before closing, compare the original task outputs and scoped inventory against handled, excluded and missing effects. A successful tool call cannot detect an omitted resource. Call `finish_project_review` even for zero records. Include `review.summary` with scope and evidence beyond records, `gaps` for unchecked sources or attribution, and `candidates_reconciled: true` only after accounting for every material candidate or explicitly reporting the gap.

Only `status: closed` confirms closure. Use `next_session_id` for later work. On refusal, interruption or unavailable MCP, report pending work and why. Never substitute another store or open an empty successor to bypass failure. Report gaps even after closure. Avoid promises of automatic cleanup or claims of exhaustive coverage. Follow [presentation guidance](../uncamp/presentation.md).
