---
name: trace-memory-writer
description: Record project-work setup and resource decisions with evidence, ownership, consumers and conditions; revise Item / Actions and preserve verified workload-stop or artifact-retirement outcomes.
---

# Trace memory writer

Run the project-local `tracectl brief` and use its exact session ID. Never read `.trace/sessions` or `.trace/state` files; use `tracectl session-status` or `tracectl brief`.
Use `tracectl formats memory` or `tracectl formats cleanup` for the input and `tracectl record` to save it.
Do not read or explore Trace internals: `.trace/skills`, `.trace/hooks`, `.trace/bin`, `~/.*/skills/trace_runtime`, `.trace/sessions`, or `.trace/state`. For Trace context use only `tracectl brief`, `tracectl formats`, and `tracectl session-status`.

- Read the current Item / Actions instruction and preferences before changing memory.
- Choose the resource kind from evidence. Use one kind-scoped item for shared policy and add path-scoped items for exceptions. Honor suppressions.
- Record the action, full instruction, user conditions and evidence. Include decision reasoning about recreation cost, consumers and source of truth.
- Revise with a fresh event ID and the prior head as `correction_of`. Preserve caveats, unresolved choices and approval scope.
- Keep verified cleanup outcomes as separate receipts. A previous outcome does not authorize future action. Record only what was checked.
  Use `formats cleanup` for the matching process identities required on a stop receipt.
- Keep unresolved decisions visible in the harness. Paths and fingerprints must match exact standing Trash approvals.

Put JSON in `.trace/tmp` or pass it on stdin. Use the optional `trace_runtime/item-memory.md` reference when a case needs more detail. Leave unconfigured or opted-out projects alone.
