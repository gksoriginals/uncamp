---
name: trace-memory-writer
description: Record evidence-backed project resource instructions and verified setup or cleanup outcomes.
---

# Trace memory writer

Run project-local `tracectl brief` and use its SessionStart ID. Read the current Item / Actions and preferences before editing. Use `tracectl formats memory` or `tracectl formats cleanup`, then `tracectl record`. Put JSON in `.trace/tmp` or stdin.

- Item / Actions is a project-learned catalog of specific resources, not a shared list of supported kinds or actions. Add an instruction only after identifying the exact resource, researching this project's lifecycle, and verifying the relevant action.
- Project docs are research sources; they do not replace an exact Item / Actions entry for the resource.
- Record purpose, exact scope and identity, project-native documented start/stop/verify steps, sources, consumers, recreation cost, user conditions, and evidence. Keep the instruction project-specific. A label is display metadata and never selects behavior.
- Store a reusable keep preference only when the user explicitly asks for it, with its exact resource scope and conditions.
- Explain the decision: recreation cost, dependents, source of truth, what was checked, and any unknowns. Record actual outcomes separately as `cleanup_outcome`; never turn an attempt or unresolved ownership into success.
- Revise with a fresh event ID and prior head in `correction_of`. Preserve caveats, user scope, and unresolved decisions. Past outcomes do not authorize future actions.
- Reuse current memory while evidence and conditions hold. Reopen it when user direction, identity, dependents, source of truth, or lifecycle evidence conflicts.
- For Trace context, use only `tracectl brief`, `tracectl formats`, and `tracectl session-status`; do not read `.trace/sessions`, `.trace/state`, or installed runtime internals.
