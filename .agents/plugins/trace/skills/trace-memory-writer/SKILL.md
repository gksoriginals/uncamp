---
name: trace-memory-writer
description: Record evidence-backed project resource instructions and verified setup or cleanup outcomes.
---

# Trace memory writer

Use `tracectl brief` for SessionStart ID; read preferences/Item Actions. Use `formats memory` and `cleanup`; record JSON via `.trace/tmp` or stdin. Never submit empty input.

- Add an instruction after identifying the resource, researching its project lifecycle, and verifying the action. Docs alone do not replace Item / Actions memory.
- Record purpose, scope, identity, native steps, sources, consumers, recreation risk, conditions, evidence, and unknowns. A keep needs explicit user request and exact scope.
- Record every verified action as a new `cleanup_outcome`, even when reusing an instruction. Set `agent.session_id` from current `tracectl session-status`; an old receipt never covers this action. Never record unclear attempts as success. Agent stops use `outcome: "stopped"`, unique `operation_id`, and matching identity/location in `what` and `cleanup`; `stopped_default` is for Trace SessionEnd.
- Every event needs non-empty `why` and `can_go_when`, `correction_of` (null for a new event), and a one/two-word `action`. A one-task keep uses `cleanup.outcome: "kept"` and omits `cleanup.runtime_identity`; that field is only for stopped/restarted outcomes.
- Record supersession, dependencies, project-relative lifecycle, proposal/decision/outcome and regret. Capture impact with source, method, units and scope; unknown stays unknown. Age alone never authorizes removal.
- Obsolete reviews need a `coverage_receipt` of inspected/unreviewed scope. Record each proposal, user decision, verified outcome and correction separately, linked by evidence IDs. Use `resource_observation` for comparable impact with source, method, units and scope; omit unknowns.
- Revise with a fresh event ID and prior head in `correction_of`. Memory is context. Use only `brief`, `formats`, `session-status`; never read runtime internals.
