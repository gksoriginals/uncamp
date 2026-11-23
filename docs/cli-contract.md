# tracectl JSON contract

`tracectl init`, `status`, `doctor`, and `uninstall` support `--json`. Every
result includes a stable contract name and `contract_version`, currently `1.0`.
Schemas live in `skills/shared/contracts/`.

Consumers must ignore unknown fields. Compatible additions, including optional
fields, use a minor contract-version bump. Removing or changing a field's
meaning or type requires a major bump and a new schema. CLI/skills package
versioning is independent and comes from `skills/shared/VERSION`.

`status` is a read model: host detection, indexed projects, recent session
receipts, open-session count, decide-later count, and aggregate outcomes. Host
capability tiers are adapters from the onboarding research; detection is based
on PATH executables, config directories, and app bundles. `init --host auto`
configures detected, non-opted-out hosts. Opt-outs live in
`~/.trace/host-opt-outs.json` (`{"hosts":["claude"]}`); the
`TRACE_DISABLED_HOSTS` environment variable can also provide comma-separated
host opt-outs. Claude config and settings are not inspected for detection.
`doctor` reports each host's tier,
missing rule surface, and fix command. Disk artifacts are moved to Trash during
uninstall; project `.trace` state, including its installed helper and inert hook
copies, remains protected. `--purge-records` is reserved and currently rejected.
