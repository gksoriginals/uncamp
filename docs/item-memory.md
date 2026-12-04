# Project resource guidance

uncamp stores project-specific resource guidance as the shared source of truth for configured coding agents. Agents bring project and resource knowledge; uncamp records reusable, evidence-backed recommendations for situations where that project has a useful procedure.

## Data model

Each current `item_instruction` identifies one exact resource in `what` and contains one or more `recommendations`:

```json
{
  "schema_version": 2,
  "event_id": "guidance-...",
  "event_type": "item_instruction",
  "what": {
    "id": "stable-project-resource-id",
    "name": "Readable resource name",
    "kind": "Project-specific descriptive kind",
    "location": "/exact/project/resource/location"
  },
  "recommendations": [{
    "situation": "When this applies",
    "recommendation": "What the agent should consider doing",
    "scope": "Exact project/resource scope",
    "conditions": ["Required conditions"],
    "rechecks": ["Facts to check now"],
    "evidence": "Why this recommendation is supported",
    "sources": ["path/to/source", "user instruction or evidence id"]
  }],
  "claim": "observed | inferred | verified",
  "agent": {"harness": "codex", "session_id": "..."},
  "project": {"id": "...", "consumers": []},
  "created": {"at": "...", "source": "observed | inferred | discovered"},
  "correction_of": null
}
```

A resource can have multiple situations and different recommendations. Every recommendation states its scope, conditions, current rechecks, evidence, and source references. There is no global action string or free-form `why` body on guidance records. Verified cleanup or setup outcomes remain separate event types with their own event schemas.

## Write and use

Research from project files, live evidence, user direction, and relevant primary documentation. Save only reusable project-specific learning. Use `uncamp_record_project_guidance`; retrieve the current record first and pass its `event_id` as `base_event_id` when revising. A stale revision is rejected and must be reconciled against the latest record.

Use `uncamp_get_project_guidance` to retrieve candidates. The agent decides which situation applies after checking resource identity, scope, conditions, and fresh evidence. A search miss means inspect project sources and reason independently. Recommendations never grant permission. Current user direction and project safety rules take priority.

Record a completed change separately with `uncamp_record_verified_outcome`; it is a receipt, not a new recurring instruction. Revise guidance when evidence, scope, conditions, or user direction changes. A new session alone is not a reason to revise it.

Coding agents read and write these records only through uncamp MCP. A per-resource end-of-task decision (stop, keep, or leave alone) is an ordinary guidance item; a keep counts only when its sources include the user's own words (`user: ...`).
