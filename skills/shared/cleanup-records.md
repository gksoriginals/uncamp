# Cleanup outcomes for Home

Keep the version-1 memory envelope and safety rules. For an actual cleanup or a completed read-only cleanup review, attach an optional `cleanup` object to a `cleanup_outcome` event:

```json
"cleanup": {
  "outcome": "moved",
  "operation_id": "stable-unique-id-for-this-move-or-review",
  "trash_destination": "/absolute/exact/Trash/destination"
}
```

Outcomes: `moved`, `restored`, `kept`, `skipped`, `failed`, `nothing_to_clean`. Use a separate event per artifact/action, with its exact `what.location`. Use the project root for a completed `nothing_to_clean` review. `operation_id` stays the same when the same action is reported in multiple logs; a later move of a recreated artifact is a new operation. If the app journal is the source, reuse its entry id. `created.at` is the time of the action/review, not an invented artifact creation date. `evidence_ids` reference the native action receipt or the inspected scope and checks.

For `moved`, record the actual Trash destination and pre-move allocated size in `what.bytes`, with `what.completeness: known` only when measured completely; otherwise use null/partial/unknown. Only observed/verified moves count towards recorded totals. Selection sizes, proposals, incomplete inspections and plain-text claims never count as cleanup. Bytes moved to Trash are not measured free-space recovery.

For `nothing_to_clean`, include `scope_complete: true` and a nonempty `reviewed_paths` array in `cleanup`. First finish the scoped inspection, report what was checked in `why`, and record zero candidates. Missing logs or a failed/partial inspection cannot establish this outcome; use a coverage receipt describing the incomplete scope instead. Recording an outcome does not authorize any removal. Never invent a successful move or destination to satisfy this contract.

The memory writer preserves this structured object in JSONL and markdown frontmatter. Legacy unstructured notes remain readable as reported updates, without invented totals.
