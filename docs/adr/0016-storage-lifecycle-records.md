# ADR-0016: Memory-led storage review and structured outcomes

## Context

The owner clarified that necessary task work should not trigger a redundant output-creation question. Hygiene should ask about existing redundant/superseded resources across all storage categories, using memory for project-specific choices. Home needs actual skill cleanup/review outcomes, including a completed inspection with nothing to clean.

## Decision

Portable skills consult memory and inspect relevant changed storage before work and at session end. Research exact redundant or superseded items and act when the current lifecycle decision is established; otherwise ask about unresolved candidates. Explicit consent remains one valid authority path. ADR-0087 supersedes the blanket consent requirement for researched retirement. Do not hard-code project paths, tools or lifecycle choices. Reuse receipts and review changed/unreviewed work surfaces; repeated full sweeps are not routine hygiene. Broader catch-up is explicit or justified by a concrete gap; no time/token cap.

Preserve the version-1 memory envelope and add the optional structured cleanup object documented in `runtime/shared/cleanup-records.md`. It survives JSONL and markdown round trips. Stable operation ids deduplicate shared/mirrored outcomes. Only observed/verified successful moves supply cleanup totals; known complete sizes are counted, unknown sizes stay explicit. Nothing-to-clean requires a completed scope and inspected paths. Legacy prose and missing evidence never fabricate savings or a clean review.

## Alternatives and consequences

Reject parsing totals from prose or equating a successful agent run with successful cleanup. Existing memory events and journals remain readable. Older skills still produce reported updates, but do not gain invented structured outcomes. This changes workflow guidance and adds optional supporting fields, not firm consent, provenance or split-writer contracts. See ADR-0015 for presentation.

## Enqueue hook boundary after merging ADR-0014

A hook is only a small catch-up hint, never a skill run or scan. Bound stdin to currently available bytes rather than waiting for EOF. Append bounded metadata without forcing durable disk sync on the harness stop path; cleanup journals and coverage receipts remain the durability boundary. An unwritable hint queue must not fail normal harness completion. Retain host timeout protection. Portable plugin copies must match the canonical helper. This does not assert that filesystem operations can never stall; local helper timings and the open-stdin regression are recorded in the implementation brief.
