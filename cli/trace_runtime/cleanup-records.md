# Cleanup outcomes for Home

**Agents:** record outcomes with the `trace_record_verified_outcome` MCP tool. You give the item, the `outcome`, a free-text `summary` and the `evidence` you checked; for a stop, pass the `workload_pid` you noted with `trace_note_workload`. Trace fills in the identity, location, action label and operation id described below and checks the claim against the machine. The rest of this page documents the stored event format for Trace's own writers.

These records describe what happened at the recorded time. A past `kept` outcome or resource procedure is context, not a standing prohibition or permission. Recheck current use and dependencies, and follow the user's current explicit request within the safety rules.

Keep the version-1 memory envelope and safety rules. For an actual cleanup or a completed read-only cleanup review, attach an optional `cleanup` object to a `cleanup_outcome` event. Give `what.kind` a concise one- or two-word human category and set top-level `action` to the concise current operation (for example, `Removed`, `Kept`, or `Review`):

```json
"cleanup": {
  "outcome": "moved",
  "operation_id": "stable-unique-id-for-this-move-or-review",
  "trash_destination": "/absolute/exact/Trash/destination"
}
```

Outcomes: `moved`, `restored`, `kept`, `skipped`, `failed`, `nothing_to_clean`, `tool_removed`, `stopped`, `stopped_default`, `restarted`, and `kept_always`. `stopped_default` is a session-owned stop that did not need a fresh question. `kept_always` records a keep preference. `restarted` records that the user started it again. Use a separate event per artifact/action, with its exact `what.location`. Filesystem targets use canonical absolute paths. Runtime targets use `runtime://<kind>/<id>` plus a matching `what.runtime_identity` containing the resource's exact native identity. `kind` is an evidence-based label, not an allowlist or action selector. For process identities, include PID, start time and executable path; never include command arguments or secrets. A verified `stopped` receipt repeats the identity under `cleanup.runtime_identity`, which must match the item identity. Runtime targets must never enter filesystem Trash APIs. `why` and `evidence_ids` record ownership, session, current-use checks, the documented native stop action, identity recheck, and verification. Use `stopped` only after verifying the target stopped; an attempted or proposed stop is not an outcome. A stop does not count as reclaimed storage. Use the project root for a completed `nothing_to_clean` review. `operation_id` stays the same when the same action is reported in multiple logs; a later action on a recreated artifact/workload is a new operation. If the app journal is the source, reuse its entry id. `created.at` is the time of the action/review, not an invented artifact creation date. `evidence_ids` reference the native action receipt or the inspected scope and checks.

For `tool_removed` (a project tool's own removal operation), set `cleanup.tool` to the tool name and omit `trash_destination`. These are not reversible via macOS Trash; they stay report-class unless a later recovery design graduates them. For `stopped`, record the documented native action in the evidence. Stop consent and exact identity rechecks stay harness-owned; never use broad process-name termination.

Optional honest accounting fields on any cleanup object (never invent them):

- `bytes_moved_to_trash` — pre-move allocated size that left the working set
- `free_space_before` / `free_space_after` / `free_space_delta_bytes` — measured volume free space
- `only_copy_in_trash` — true when this move left unique content only in macOS Trash (no matching `.trace/rescue/` copy). Trace never empties Trash; surface this so the user sees the risk before they do.
- `rescued_copy_kept` — true when a Trace rescue copy still exists under `.trace/rescue/`

Moved-to-Trash bytes are **not** free-space recovery. Disk images (OrbStack, Docker.raw) may not shrink until a separate compact step; record that as report-only when unknown. Tool-native cleanup (Docker prune, package caches, DerivedData) is harness-chosen how: record `tool_removed` and measure after acting — Trace does not ship store adapters.

Reusable project procedures belong in the situation-based `item_instruction` recommendations; see [project resource guidance](item-memory.md). Outcome receipts remain separate from guidance.

For `moved`, record the actual Trash destination and pre-move allocated size in `what.bytes`, with `what.completeness: known` only when measured completely; otherwise use null/partial/unknown. Only observed/verified moves count towards recorded totals. Selection sizes, proposals, incomplete inspections and plain-text claims never count as cleanup. Bytes moved to Trash are not measured free-space recovery.

For `nothing_to_clean`, include `scope_complete: true` and a nonempty `reviewed_paths` array in `cleanup`. First finish the scoped inspection, report what was checked in `why`, and record zero candidates. Missing logs or a failed/partial inspection cannot establish this outcome; use a coverage receipt describing the incomplete scope instead. Recording an outcome does not authorize any removal. Never invent a successful move or destination to satisfy this contract.

The memory writer preserves this structured object in JSONL and markdown frontmatter. Legacy unstructured notes remain readable as reported updates, without invented totals.
