# tracectl JSON contract

`tracectl init`, `status`, `doctor`, `uninstall`, and `prefs` support `--json`. Every
result includes a stable contract name and `contract_version`, currently `1.2`.
The output schemas are defined together as `CLI_CONTRACT_SCHEMAS` in
`skills/shared/cli_contract.py` and travel with the shared CLI implementation.

Consumers must ignore unknown fields. Compatible additions, including optional
fields, use a minor contract-version bump. Removing or changing a field's
meaning or type requires a major bump and a new schema. CLI/skills package
versioning is independent and comes from `skills/shared/VERSION`.

`status` is a read model: host detection, indexed projects, recent session
receipts, open-session count, decide-later count, and aggregate outcomes. Host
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

`prefs get`, `prefs set-mode`, `prefs suppress`, `prefs unsuppress`, and
`prefs keep-workload` read or update the canonical project
`.trace/preferences.json` through `skills/shared/preferences.py`. They preserve
unknown JSON fields in contract responses and return the current normalized
preference record.
