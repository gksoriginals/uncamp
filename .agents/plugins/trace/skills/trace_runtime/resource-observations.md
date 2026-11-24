# Task-scoped resource observations

Use `resource_observation` events for actual numeric measurements captured by a coding-agent harness during a relevant project task. These records feed the in-app Project impact surface; they do not create Item / Actions rows or authorize cleanup.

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
    "attribution": "host",
    "readings": [
      {"dimension": "cpu", "name": "Average utilization", "value": 34.2, "unit": "%", "qualifier": "average"}
    ]
  }
}
```

Supported dimensions are `cpu`, `gpu`, `memory`, `temperature`, `battery`, `processes`, `ports`, `containers`, `simulators`, `disk`, `tokens`, and `energy`. `network` is not a dimension. Each reading has a human-readable name, numeric value, unit and optional qualifier such as `peak`, `average`, `snapshot`, `used` or `drain rate`. `scope`, `observed_at`, `source` and event-level evidence IDs are required. Record only values actually returned by the tool; keep the source's scope and uncertainty in `why` and the measurement scope.

## Capturing useful project-impact evidence

The harness chooses whether a measurement would help the current resource decision and which host-native tools are available. Capture only a one-time snapshot or bounded task measurement when relevant; never start Trace-owned polling, a daemon, timer or background monitor. A build, test run, simulator session, container workload or setup comparison may be a useful scope when it materially affects local resource use.

- Identify the project and task in the event's `project` and `resource_observation.scope`. State whether a value describes the whole host or an attributable project process/workload. A host snapshot taken during project work shows conditions at that time; it does not prove that project caused them.
- Set `resource_observation.attribution` to `host`, `project_process` or `unknown`. Use `project_process` only when the measurement tool identifies ownership; do not infer it from timing alone. Older records without this field display as attribution unknown.
- Prefer comparable before/after or task-phase readings only when the same measure, unit, source meaning, workload scope, duration and relevant machine conditions are recorded. If the harness cannot establish a comparable pair, record independent observations and do not claim a trend or improvement.
- For CPU, GPU, memory and thermal data, keep the measured quantity explicit: utilization, memory in use/pressure, temperature, or another named metric. Do not convert host-wide values into project attribution.
- Battery charge percentage is context only. Call something drain only when the harness measures power/energy over a stated duration and records charging state and scope. Do not infer drain from a percentage snapshot.
- Use the source's precision and limits. If a metric or process cannot be measured with available tools, omit it; never fabricate a zero or substitute another dimension.

Observations are point-in-time/task-scoped. Trace does not sample, poll or refresh them in the background. Project impact charts keep projects separate and display recorded observations with their provenance; they must not label them live/current or infer a trend, battery drain, energy savings or causal attribution from a single host snapshot.
