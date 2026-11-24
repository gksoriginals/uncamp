# ADR-0070: One system, idle baseline, stop by default

- **Status:** accepted. The named-tool examples in §4 are superseded by [ADR-0071](0071-any-resource-no-hardcoded-judgment.md).
- **Date:** 2026-11-22
- **Deciders:** Gopi
- **Supersedes:** the 70% storage north star in the PRD and ADR-0062 §7; the “no health score” sentences in ADR-0065, ADR-0068, and ADR-0069; the batched keep/stop/defer question in ADR-0062 §3 and ADR-0063 §4; the “next session drains the queue” sentence in ADR-0014; the Decide-later bell as a Home surface; token cost hidden on Home

## Context

Storage cleanup already works and stays behind Trash plus approval. Sessions still leave workloads, shared-cache growth, and `/tmp` scratch, and agents spend a large token budget reading Trace’s own source to do ordinary bookkeeping. Headless Cursor fires `sessionEnd`, not `stop`. A queue drain that rewrites the file can drop a concurrent append. Throwaway clones under `/tmp` were landing in the user index.

## Decision

1. **One system, four dimensions.** Storage, workloads, setup, and health are dimensions of one session, not separate products. Storage behavior does not change.
2. **Idle baseline replaces the 70% byte target.** A session records a cheap point snapshot at start and the same readings at end. Success is the Mac back at that baseline: session-owned processes, ports, containers, simulators, leftover memory and CPU, and disk delta including shared caches and `/tmp` scratch. There is no sampler daemon.
3. **Health score.** The score is how many of those resource readings returned. `Back to baseline` means none are off. `N off` names the count. Token spend is reported on the session and does not by itself mark the Mac off baseline.
4. **Stop session-owned workloads by default.** Stop the process tree and the process group, including a detached process the session started. Which process that is comes from provenance, not from a tool name ([ADR-0071](0071-any-resource-no-hardcoded-judgment.md)). Recheck pid, start time, and cwd or command immediately before the signal. Keep-preferences stay. Processes the session does not own are never signaled. Record every stop. Disk deletion still needs Trash and an explicit yes.
5. **Drain outside an open session.** `tracectl drain-hooks`, project install, and the next SessionStart hand queued cues into `.trace/pending-cues.jsonl` so an append is not stranded until some later agent happens to look.
6. **Hooks.** Project install copies `enqueue.py` together with `resolve_shared.py` and `cue_context.py`. Re-running the installer repairs a copy that only had `enqueue.py`. Cursor’s session-end trigger is `sessionEnd`. Codex runs a hook only after `[hooks.state."<path>:stop:0:0"] trusted_hash` is set in `~/.codex/config.toml`; install prints that and does not write the file.
7. **Entry points.** `tracectl brief`, `session-start`, `note-workload --file`, `session-end`, and `drain-hooks` are the short commands. Memory and workload JSON come from a file or stdin, never from shell-interpolated text.
8. **Index.** `upsert_project` is locked. Roots under `/tmp`, `/private/tmp`, or `/var/folders` are not written to the user index and are hidden on Home.
9. **App.** The title area has Insights and Projects, with Insights first. Projects retains the project cards and actions. Insights uses shared project, period, agent, and outcome filters with separate charts for reliable completed baseline outcomes, each before-and-after reading, session-owned workloads stopped or kept, approved Trash moves, outside-project footprint (marking lower bounds), and Trace direct/context token estimates. Partial and unscored receipts stay distinct; only completed, reliable receipts enter the baseline outcome chart. The app remains read-only for cleanup.

## Consequences

Agents can close a session without reading schema source. The app and the skills share `runtime/shared/session.schema.json`. Storage tests and storage eval expectations stay as they are. `record_only` still never Trashes. A keep kind is a preference, not a guess.

## What would change it

A session-owned stop that hits a process the user needed and had not marked keep. A health score that treats token spend as a leftover on the Mac. A host whose session-end hook cannot append one queue line.
