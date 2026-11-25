---
name: trace-memory-writer
description: Record evidence-backed project resource instructions and verified setup or cleanup outcomes.
---

# Trace memory writer

Use project-local `tracectl brief` for SessionStart ID; read preferences and Item / Actions. Use `formats memory` and `cleanup`. Write JSON in `.trace/tmp` or stdin; never submit empty input.

- Research exact purpose, scope/identity, native lifecycle, supersession, consumers, source-of-truth/recreation risk, conditions and evidence. Record the decision and verified action separately. A keep requires an explicit user request and exact scope.
- Research can authorize retirement of an exact resource only while current evidence meets its conditions. It is never blanket category/path authority; recheck identity and consumers before each action. Unknown stays unknown; age alone never authorizes action.
- Record each verified action as a new `cleanup_outcome`, even when reusing an instruction. Use the current `session-status` ID. Agent stops use `outcome: stopped`, unique `operation_id`, and matching identity/location in `what` and `cleanup`; `stopped_default` is for Trace SessionEnd. Never report an unclear attempt as success.
- Every event needs non-empty `why` and `can_go_when`, `correction_of` (null for new), and a one/two-word `action`. One-task keeps use `cleanup.outcome: kept` and omit `cleanup.runtime_identity`.
- Record supersession, dependencies, project lifecycle, decision/outcome and regret. Link obsolete reviews, decisions and outcomes by evidence IDs; include inspected/unreviewed coverage. Measure impact only with a reliable source, method, units and scope.
- Revise with a fresh event ID and prior head in `correction_of`. Memory is context. Use only `brief`, `formats` and `session-status`; never read runtime internals.
