# ADR-0070: One system, idle baseline, stop by default

- **Status:** accepted. The named-tool examples in §4 are superseded by [ADR-0071](0071-any-resource-no-hardcoded-judgment.md); agent-facing `tracectl` entry points are superseded by [ADR-0094](0094-situation-based-shared-project-guidance.md). ADR-0087 governs baseline-resource removal.
- **Date:** 2026-11-22
- **Deciders:** Gopi
- **Supersedes:** the 70% storage north star in the PRD and ADR-0062 §7; the “no health score” sentences in ADR-0065, ADR-0068, and ADR-0069; the batched keep/stop/defer question in ADR-0062 §3 and ADR-0063 §4; the “next session drains the queue” sentence in ADR-0014; the Decide-later bell as a Home surface; token cost hidden on Home

## Context

Storage cleanup already uses macOS Trash. Sessions still leave workloads, shared-cache growth, and `/tmp` scratch, and agents spend a large token budget reading Trace’s own source to do ordinary bookkeeping. Headless Cursor fires `sessionEnd`, not `stop`. A queue drain that rewrites the file can drop a concurrent append. Throwaway clones under `/tmp` were landing in the user index.

## Decision

1. **One system, four dimensions.** Storage, workloads, setup, and health are dimensions of one session, not separate products. Storage behavior does not change.
2. **Idle baseline replaces the 70% byte target.** A session records four cheap readings at start and end: session-owned process count, memory and CPU used by those processes, and tracked disk growth including shared caches and `/tmp` scratch. Hooks do not measure listening ports, and no host-wide container or simulator counts are used. There is no sampler daemon.
3. **Health score.** V1 scores four raw readings: processes, memory, CPU, and disk. An increase is off baseline only when it exceeds that metric's noise floor: processes have no increase allowance; memory uses `max(8 MiB, 5% of start)`; CPU uses `max(2 percentage points, 10% of start)`; disk uses `max(64 KiB, 1% of start)`. The score is the number within tolerance. `Back to baseline` means all four reliably measured readings are within tolerance. `N off` names the count. Partial or missing readings are unscored, never passes. Setup cues are tracked separately and do not change this score. Token spend is reported on the session and does not by itself mark the Mac off baseline.
4. **Stop session-owned workloads by default.** Stop the process tree and the process group, including a detached process the session started. Which process that is comes from provenance, not from a tool name ([ADR-0071](0071-any-resource-no-hardcoded-judgment.md)). Recheck pid, start time, and cwd or command immediately before the signal. Keep-preferences stay. Processes the session does not own are never signaled. Record every stop. Other resource removal requires explicit user approval; `record_only` provides a no-action preview.
5. **Drain outside an open session.** Historical `tracectl drain-hooks` entrypoint is retired. Host hooks and the Trace app handle queued cues; an append is not stranded until a later agent happens to look.
6. **Hooks.** Project install copies `enqueue.py` together with `resolve_shared.py` and `cue_context.py`. Re-running the installer repairs a copy that only had `enqueue.py`. Cursor’s session-end trigger is `sessionEnd`. Codex runs a hook only after `[hooks.state."<path>:stop:0:0"] trusted_hash` is set in `~/.codex/config.toml`; install prints that and does not write the file.
7. **Entry points.** Historical agent-facing command examples here are superseded by ADR-0094. Agents use Trace MCP; host lifecycle hooks use shared runtime code. The native app retains the separate installer/admin `tracectl` contract.
8. **Index.** `upsert_project` is locked. Roots under `/tmp`, `/private/tmp`, or `/var/folders` are not written to the user index and are hidden on Home.
9. **App.** The title area has Insights and Projects, with Insights first. Projects retains the project cards and actions. Insights uses shared project, period, agent, and outcome filters. Its first chart combines per-session outcomes for the four current baseline metrics and distinguishes within-tolerance, off-tolerance, partial, missing, and unscored readings; a separate before/after chart for each metric follows immediately. Legacy metric IDs outside the current baseline contract are not presented as current baseline outcomes. Setup and Trace impact charts follow separately. Only completed, reliable readings enter baseline success. The app remains read-only for cleanup.

## Consequences

Agents can close a session without reading schema source. The app and the skills share `runtime/shared/session.schema.json`. Storage tests and storage eval expectations stay as they are. `record_only` previews researched decisions but never Trashes. A keep kind is a preference, not a guess.

## What would change it

A session-owned stop that hits a process the user needed and had not marked keep. A health score that treats token spend as a leftover on the Mac. A host whose session-end hook cannot append one queue line.
