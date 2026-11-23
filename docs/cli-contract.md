# tracectl JSON contract

`tracectl init`, `status`, `doctor`, `uninstall`, `prefs`, `projects`, `memory`, and
`run` support `--json`. Every result includes a stable contract name and
`contract_version`, currently `1.3`.
The output schemas are defined together as `CLI_CONTRACT_SCHEMAS` in
`skills/shared/cli_contract.py` and travel with the shared CLI implementation.
When a command fails with `--json`, it emits this envelope on stdout and exits
nonzero: `{"contract":"trace.cli/<command>","contract_version":"1.3","status":"error","error":{"code":"...","message":"..."}}`.
The `error` object requires string `code` and `message` fields. The app displays
`error.message`; `memory set` uses `item_not_found` when the item does not exist.

Consumers must ignore unknown fields. Compatible additions, including optional
fields, use a minor contract-version bump. Removing or changing a field's
meaning or type requires a major bump and a new schema. CLI/skills package
versioning is independent and comes from `skills/shared/VERSION`.

`status` is the app read model: host detection, indexed projects with evidence
and mirrored mode, current Item / Actions rows, session records, open
Decide-later rows, activity events and aggregate outcomes. `status --project
PATH --json` scopes those rows to one project. `projects scan|dismiss|restore`
owns persisted discovery state; `projects untrack` removes a project from the
app index and selected roots without unwiring it. Host
capability tiers are adapters from the onboarding research; detection is based
on PATH executables, config directories, and app bundles. `init --host auto`
configures detected, enabled hosts. Persistent opt-outs live in
`~/.trace/host-opt-outs.json`; use `tracectl init --disable-host H` and
`--enable-host H`. `TRACE_DISABLED_HOSTS` is an additional process-level
override. If the install manifest lists a host but its Trace files are all gone,
status and doctor show it as disabled; auto-init leaves it alone until an
explicit `init --host H`. Claude config and settings are never inspected.

Host adapters write tagged Trace rule blocks to documented global rule files
and to project rule files when `init --project` is used. Hosts with documented
hook/plugin surfaces call the shared `~/.trace/bin/trace-hook`; other hosts
receive their documented rule surface and next-session fallback. Doctor reports
disabled hosts with the enabling command, and actionable missing files/hooks
for enabled hosts. Session-linked Trash ledger rows are included in that
session's `disk_reclaimed`; unlinked rows still contribute to project totals.

| Tier | Hosts and limits |
| --- | --- |
| Tier 1 | Codex, Claude Code, Cursor local, Gemini CLI, Antigravity, Goose, Factory Droid |
| Tier 1 with host limits | Copilot (hooks preview), Devin Desktop (start fallback), Cline (hooks opt-in), Amp (agent-end fallback), OpenCode (next-start fallback), Kiro (session-end on CLI V3), Junie (early-access hooks) |
| Tier 2 | Roo Code, Zed |
| Tier 3 | Aider |

Disk artifacts move to Trash during uninstall. Project `.trace` state remains
protected by default. `uninstall --purge-records` moves Trace session, memory,
and ledger records to Trash and requires explicit `--yes`; it never permanently
deletes records. With `--project`, it includes that project's record paths.

`prefs get`, `prefs set-mode`, `prefs suppress`, `prefs suppress-item`,
`prefs unsuppress`, and `prefs keep-workload` read or update the canonical project
`.trace/preferences.json` through `skills/shared/preferences.py`. They preserve
unknown JSON fields in contract responses and return the current normalized
preference record.

`prefs app-get` and `prefs app-set --key KEY --value JSON` store app configuration
under `~/.trace/app-preferences.json`; the app's appearance remains local UI
state. `init --project PATH --project-only --host HOST --mode local|standard`
configures one project through the existing project installer. `uninstall
--project PATH` unwires only that project and retains its `.trace` records.

`memory set --project PATH --item ID --base-event-id EVENT_ID` appends a revision
to the current item. A stale base event is rejected. `run start --project PATH
--agent cursor|codex --json` creates a headless review and returns a `run_id`;
`run status --run-id ID` reads its state/output and `run cancel --run-id ID`
cancels only the process group created for that run. `--background` marks starts
made by the app's optional scheduler in CLI preferences. Cleanup consent and
Trash enactment remain harness-owned under ADR-0058.
