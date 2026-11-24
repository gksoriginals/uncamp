# `tracectl` CLI and JSON contract

This reference follows the command parser and response schemas implemented in `cli/trace_runtime/cli_contract.py` and the helper dispatch table in `cli/trace_runtime/scripts/tracectl`.

## Contract envelope

The app-facing commands return a JSON object when passed `--json`. The current contract version is `1.3`.

```json
{
  "contract": "trace.cli/status",
  "contract_version": "1.3",
  "status": "ready"
}
```

The `contract` value is `trace.cli/COMMAND`. Successful responses include the command's fields described below. Error responses use the same envelope and include:

```json
{
  "contract": "trace.cli/status",
  "contract_version": "1.3",
  "status": "error",
  "error": {"code": "invalid_request", "message": "..."}
}
```

Argument errors also use this error envelope if a recognized contract command and `--json` are present. `code` distinguishes invalid requests, missing items and internal failures where the implementation supplies a more specific error.

## App-facing contract commands

| Command | Success fields beyond envelope | Purpose |
| --- | --- | --- |
| `doctor --json` | `hosts`, `missing`, `fixes` | Installation and host readiness |
| `init --json` | `hosts`, `actions` | Install/configure skills, host hooks and project wiring |
| `status --json` | `hosts`, `projects`, `sessions`, `open_sessions`, `decide_later_count`, `totals`; may include `items`, `decide_later`, `activity`, `events`, `discoveries`, `app_preferences` | App read model for configured or selected projects |
| `uninstall --json` | `actions` | Remove host/project wiring; optionally purge records under explicit guards |
| `prefs ... --json` | `project`, `preferences`; saved changes may include `actions` | Read or update app/project preferences |
| `projects ... --json` | `projects`, `discoveries` | Scan or manage project discoveries |
| `memory set --json` | `item`, `event_id` | Append a revision to a current Item / Actions instruction |
| `run ... --json` | `run_id` | Start, inspect or cancel an agent run |

Additional successful `status` values include `ready`; `init` reports `installed` or `dry-run`; `uninstall` reports `uninstalled` or `dry-run`; preference and project operations report their saved or ready state. The exact payload can include additional fields as the app read model evolves. Consumers should tolerate unknown fields.

### `init`

```text
tracectl init [--project PATH] [--project-only] [--host auto|all|NAME[,NAME...]]
              [--disable-host NAME | --enable-host NAME]
              [--mode local|standard] [--skills NAME[,NAME...]] [--dry-run] [--json]
```

Host install can be limited to selected skills. Project setup writes host rule surfaces and lifecycle hook wiring for the selected hosts and registers the project. A `.trace/opt-out` file skips project configuration. Host enable/disable is stored as a host opt-out setting.

### `status` and `projects`

```text
tracectl status [--project PATH] [--json]
tracectl projects scan [--json]
tracectl projects dismiss --path PATH [--json]
tracectl projects restore --path PATH [--json]
tracectl projects untrack --path PATH [--json]
```

Status aggregates host readiness, project records, sessions, current items, decisions, activity, events, discovery suggestions and totals. Supplying `--project` narrows the project rows and returns detailed session records for that path.

### `prefs`

```text
tracectl prefs get --project PATH [--json]
tracectl prefs set-mode --project PATH --mode default|record_only [--json]
tracectl prefs suppress --project PATH --location LOCATION [--what-id ID] [--name NAME] [--json]
tracectl prefs suppress-item --project PATH --item-id ID --location LOCATION --kind KIND [options]
tracectl prefs unsuppress --project PATH [--location LOCATION | --what-id ID] [--json]
tracectl prefs keep-workload --project PATH --kind KIND [--json]
tracectl prefs app-get [--json]
tracectl prefs app-set --key KEY --value JSON [--json]
```

`record_only` is a project preference that allows recording while refusing cleanup operations. Suppression can be keyed to an item, location, member paths, or kind scope. Keep-workload records a harness-chosen kind without assigning meaning to it in the runtime.

### `note-workload`

`tracectl note-workload --session-id ID --file FILE|- [--json]` accepts one workload, a list, or `{"workloads":[...]}`. Each workload needs only a live `pid`; Trace fills `pgid` and `ps` `started_at` from the process table, and a sandboxed shell that cannot read `ps` is recorded as unverified for SessionEnd to check. Optional `cwd`, `command`, and harness-chosen `kind` describe the note. A user-requested keep for this session only uses `"keep": true` and optional `"reason": "..."`; SessionEnd verifies that the pid is a workload this session owns before keeping its tree. This is recorded as `kept_requested` at SessionEnd and does not alter project preferences. Standing `keep_workload_kinds` preferences apply only when the user wants that kind always kept. SessionStart's only Trace context is one line pointing at this command ([ADR-0083](adr/0083-lean-session-start.md)). The input schema is `NOTE_WORKLOAD_SCHEMA` in `cli/trace_runtime/contracts.py`.

### `keep`

`tracectl keep [--session-id ID] [--kind KIND] [--reason TEXT] [--json] -- CMD [ARGS...]` starts CMD from the current directory in a new session (detached from the agent's shell, so the harness's command cleanup cannot end it), sends its output to `.trace/tmp/keep-*.log`, and records it as this session's workload with `"keep": true` in one step. It prints `Kept pid N for session ID (log: PATH)`. The agent chooses the command; Trace owns only the detaching and the record. SessionEnd leaves the kept tree running.

### `memory` and `run`

```text
tracectl memory set --project PATH --item ID [--base-event-id ID]
                    [--action TEXT] [--memory TEXT] [--json]
tracectl run start --project PATH --agent cursor|codex [--prompt TEXT] [--background] [--json]
tracectl run status --run-id ID [--json]
tracectl run cancel --run-id ID [--json]
```

`memory set` changes the current action and/or memory text by appending an event. If `--base-event-id` is supplied and the item has changed since it was read, the command rejects the stale edit. `run start` currently has headless launchers for Cursor and Codex. Run status contains process state and a bounded output tail in addition to the common response fields.

## Helper commands

The thin dispatcher routes helper commands to `cli/trace_runtime/scripts/`. These commands do not all use the `trace.cli/*` envelope; check their own `--help` and `formats` output.

```text
full-pass, find-signals, drain-hooks, consent-check, trash-check,
trash-path, trash-worktree, rescue-paths, space-account, coverage-report,
project-root, setup-change-cue, session-start, session-end,
session-status, session-usage, note-workload, keep, brief, formats,
kind-upsert, record, items
```

`tracectl formats` publishes input formats for `session`, `workload`, `memory`, `cleanup`, and `items`. JSON/file inputs are passed by file or standard input; the skills direct agents to keep transient inputs and logs in the project's `.trace/tmp/`.

## Compatibility

`app/Trace/Services/TraceCLIClient.swift` requires valid JSON containing `contract`, `contract_version`, and a version whose major number is `1`. It checks the expected contract name on status, projects, and supported typed calls. Exit status must be zero for a successful response. Error JSON is decoded for the displayed message when a command exits nonzero.

The response schemas are defined by `CLI_CONTRACT_SCHEMAS` in `cli/trace_runtime/cli_contract.py`. That definition is the source for required success fields and the common error shape. Standalone helper outputs are implemented by their respective scripts and are not covered by those app-facing schemas.
