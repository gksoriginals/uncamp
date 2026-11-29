---
name: trace-memory-writer
description: Record evidence-backed project resource instructions and verified setup or cleanup outcomes.
---

# Trace memory writer

Use Trace MCP tools for all Trace Item / Actions reads and writes. Call `trace_get_project_guidance` with the project root, resource and situation; judge evidence, scope, conditions and rechecks yourself. A no-match is a search miss: use project sources and current evidence with your own reasoning. If a required Trace MCP tool is unavailable, report that Trace memory access is unavailable; do not switch to the CLI or another memory store.

Use `trace_record_project_guidance` for evidence-backed additions or revisions. Each resource instruction has one or more situation-specific recommendations; each recommendation includes `situation`, `recommendation`, `scope`, `conditions`, `rechecks`, `evidence`, and `sources`. Do not flatten guidance into a global action or `why` field. Revisions pass the latest `event_id` as `base_event_id`; on stale-write error, retrieve again. `trace_record_verified_outcome` records only completed, verified actions and requires a unique `cleanup.operation_id`. Tools write memory; they never enact actions.

Use Trace MCP for all agent-invoked reads and writes, including project review, status, preferences, workload bookkeeping and memory. Host lifecycle hooks are a separate adapter and call shared Trace code directly; agents do not invoke lifecycle CLI commands. If MCP is missing, report an integration failure rather than switching interfaces.

- Research identity/scope, purpose, lifecycle, supersession, consumers, source-of-truth/recreation risk and conditions. Record guidance separately from outcomes. A keep requires explicit user direction.
- Research is not permission. Remove only after approval for that exact action and immediate identity/consumer rechecks. Unknown stays unknown; age alone proves nothing.
- Record each completed action as a new `cleanup_outcome` with current session ID and unique operation ID. Agent stops use `outcome: stopped` and matching identity/location; `stopped_default` is for Trace SessionEnd. Never report an unclear attempt as success.
- Outcome events need their event-specific receipt fields, including `why`, `can_go_when`, and evidence identifiers. One-task keeps use `cleanup.outcome: kept` without `cleanup.runtime_identity`.
- Link evidence IDs, record reviewed/unreviewed coverage, and quantify impact only with reliable source, method, units and scope. Revise with a fresh event ID and prior head. Memory is context; never read runtime internals.
