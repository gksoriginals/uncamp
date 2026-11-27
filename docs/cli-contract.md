# `tracectl` CLI and JSON contract

This reference covers the native Trace app and installer command interface implemented in `cli/trace_runtime/cli_contract.py`. Agent operations use the Trace MCP interface documented in [mcp-interface.md](mcp-interface.md).

## Contract envelope

The app-facing commands return a JSON object when passed `--json`. The current contract version is `1.4`.

```json
{
  "contract": "trace.cli/status",
  "contract_version": "1.4",
  "status": "ready"
}
```

The `contract` value is `trace.cli/COMMAND`. Successful responses include the command's fields described below. Error responses use the same envelope and include:

```json
{
  "contract": "trace.cli/status",
  "contract_version": "1.4",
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
| `status --json` | `hosts`, `projects`, `sessions`, `open_sessions`, `decide_later_count`, `totals`; may include `items`, `decide_later`, compact `activity`, `discoveries`, `app_preferences` | App read model for configured or selected projects |
| `uninstall --json` | `actions` | Remove host/project wiring; optionally purge records under explicit guards |
| `prefs ... --json` | `project`, `preferences`; saved changes may include `actions` | Read or update app/project preferences |
| `projects ... --json` | `projects`, `discoveries` | Scan or manage project discoveries |
| `memory set --json` | `item`, `event_id` | Append a revision to a current Item / Actions instruction |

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

Status aggregates host readiness, project records, sessions, current items, decisions, compact activity, discovery suggestions and totals. Activity is capped at 200 rows and carries only fields needed to render the app Activity screen. Supplying `--project` narrows the project rows and returns detailed session records for that path.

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

### `memory`

```text
tracectl memory set --project PATH --item ID [--base-event-id ID]
                    [--action TEXT] [--memory TEXT] [--json]
```

`memory set` is retained for the native app's detailed-memory editor. It changes the current action and/or memory text by appending an event. If `--base-event-id` is supplied and the item has changed since it was read, the command rejects the stale edit. Agent skills use MCP for instruction creation and revision.

The CLI intentionally exposes no helper dispatch for agent workflows. Commands such as item lookup/record, session status, workload notes and project review are provided by MCP so hosts do not need to follow a shell command protocol. Session lifecycle hooks call shared runtime code directly.

## Compatibility

`app/Trace/Services/TraceCLIClient.swift` requires valid JSON containing `contract`, `contract_version`, and a version whose major number is `1`. It checks the expected contract name on status, projects, and supported typed calls. Exit status must be zero for a successful response. Error JSON is decoded for the displayed message when a command exits nonzero.

The response schemas are defined by `CLI_CONTRACT_SCHEMAS` in `cli/trace_runtime/cli_contract.py`. That definition is the source for required success fields and the common error shape. Agent operations are MCP tools and are documented separately in [the MCP interface](mcp-interface.md); their results do not use this CLI envelope.
