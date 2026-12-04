---
name: uncamp-memory-writer
description: Record evidence-backed project resource instructions and verified setup or cleanup outcomes.
---

# uncamp memory writer

Use uncamp MCP tools for all uncamp Item / Actions reads and writes. Call `uncamp_get_project_guidance` with the project root to read the catalogue, decide which items concern the resource, and fetch those by `item_ids`; judge evidence, scope, conditions and rechecks yourself. If the resource has no item yet, use project sources and current evidence with your own reasoning. If a required uncamp MCP tool is unavailable, report that uncamp memory access is unavailable; do not switch to the CLI or another memory store.

Use `uncamp_record_project_guidance` for evidence-backed additions or revisions. Each resource instruction has one or more situation-specific recommendations; each recommendation includes `situation`, `recommendation`, `scope`, `conditions`, `rechecks`, `evidence`, and `sources`. Do not flatten guidance into a global action or `why` field. Revisions pass the latest `event_id` as `base_event_id`; on stale-write error, retrieve again. `uncamp_record_verified_outcome` records only completed, verified actions and requires a unique `cleanup.operation_id`. These tools write memory; they never act on resources.

- Research identity/scope, purpose, lifecycle, supersession, consumers, source-of-truth/recreation risk and conditions. Record guidance separately from outcomes. Never assume a keep: a keep needs an explicit user ask or a memory entry the user confirmed. When the user states or confirms a decision, add their words as a source starting with `user:`.
- Research is not permission. Remove only after approval for that exact action and immediate identity/consumer rechecks. Unknown stays unknown; age alone proves nothing.
- Record each completed action as a new `cleanup_outcome` with current session ID and unique operation ID. Agent stops use `outcome: stopped` with matching identity and location. Never report an unclear attempt as success.
- Record completed actions with `uncamp_record_verified_outcome`: the item, the `outcome`, a `summary` in your own words and the `evidence` you checked. For a stopped process, pass the `workload_pid` you noted with `uncamp_note_workload`; uncamp fills in its identity and confirms it is gone. A Trash move needs `trash_destination`; uncamp confirms the source is gone and the destination exists.
- Link evidence IDs, record reviewed/unreviewed coverage, and quantify impact only with reliable source, method, units and scope. Revise with a fresh event ID and prior head. Memory is context; never read runtime internals.
