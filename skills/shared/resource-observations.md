# Task-scoped resource observations

Use `resource_observation` events for actual numeric measurements captured by a coding-agent harness during a relevant project task. These records feed the in-app Resource insights panel; they do not create Item / Actions rows or authorize cleanup.

```json
{
  "schema_version": 1,
  "event_id": "observation-unique-id",
  "event_type": "resource_observation",
  "what": {
    "id": "build-resource-observation",
    "name": "Build resource observation",
    "kind": "resource observation",
    "location": "/project/root"
  },
  "action": "Observed",
  "why": "Task-scoped reading during the project build; it does not establish an idle baseline.",
  "claim": "observed",
  "agent": {"harness": "codex", "session_id": "session-id"},
  "project": {"id": "project-id"},
  "created": {"at": "2026-11-21T12:00:00Z", "source": "observed"},
  "can_go_when": "Retain as project evidence while useful; a newer observation can supersede it in the insights summary.",
  "evidence_ids": ["native-tool-receipt-or-log-reference"],
  "correction_of": null,
  "resource_observation": {
    "scope": "One Release build, measured during compilation",
    "observed_at": "2026-11-21T12:00:00Z",
    "source": "host-native measurement tool",
    "readings": [
      {"dimension": "cpu", "name": "Average utilization", "value": 34.2, "unit": "%", "qualifier": "average"}
    ]
  }
}
```

Supported dimensions are `cpu`, `gpu`, `memory`, `temperature` and `battery`. Each reading has a human-readable name, numeric value, unit and optional qualifier such as `peak`, `average`, `snapshot`, `used` or `drain rate`. `scope`, `observed_at`, `source` and event-level evidence IDs are required. Record only values actually returned by the tool; keep the source's scope and uncertainty in `why` and the measurement scope.

Observations are point-in-time/task-scoped. Trace does not sample, poll or refresh them in the background. The panel shows the newest recorded reading per dimension with its project and observation time; it must not label that reading live/current or infer a trend, battery drain, energy savings or causal attribution from a single point.
