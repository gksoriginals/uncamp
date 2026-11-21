# ADR-0064: Harness-owned discovery and project-resource scope

- **Status:** accepted
- **Date:** 2026-11-21
- **Deciders:** Gopi
- **Related:** [ADR-0054](0054-what-why-harness-chooses-how.md), [ADR-0059](0059-collapse-discovery-full-record-only.md), [ADR-0060](0060-trace-cli-path-helper.md), [ADR-0062](0062-unified-resource-insights-panel.md), [ADR-0063](0063-agent-invoked-resource-lifecycle-no-monitor.md)

## Context

Trace's product scope now covers project-work storage, active workloads and project-local setup hygiene. The harness has project context and host tools for discovery and action. Trace's `find_signals` helper is useful as a narrow storage snapshot, but automatically running it from SessionStart or `full_pass`, and instructing agents to use it before substantial inspection, turns an optional shortcut into a Trace-owned discovery path.

## Decision

1. **Harness owns discovery and action selection.** Skills require relevant project-resource inspection and evidence-backed Item / Actions, but do not require a Trace discovery command, fixed folder taxonomy, resource scanner or host capability. The harness chooses tools appropriate to the project and host.
2. **Keep `find-signals` optional and limited.** It may report its existing storage-oriented facts (Git worktrees, lockfile hashes, top-level folder sizes and Docker usage). It is not exhaustive, does not inspect process/CPU/GPU/memory/temperature/battery usage, and never decides or authorizes action. It is not run automatically by SessionStart or `full_pass`.
3. **Keep `full_pass` a wake/reconciliation handoff.** It drains queued cues, exposes current Item / Actions, coverage and Trash-only-copy risks, and marks when first inventory is needed. It does not scan resources or manufacture inventory facts. The coding-agent harness performs and records the inventory using its available tools.
4. **Trace's built tools stay at shared boundaries.** Trace may own memory/schema/indexing, wake/coverage coordination and safety-critical filesystem checks/enact helpers. It does not build general process, container, simulator or energy managers when the harness can use its native capabilities. Tool-native actions remain harness-chosen and recorded.
5. **Product scope is project work.** Trace may manage stored project artifacts, project-owned or session-owned workloads and project setup that affects local resource use. This does not make Trace a general macOS resource monitor, optimizer or cleaner.

## Consequences

- SessionStart wakes from queued hooks, coverage/reconciliation state or a missing Item / Actions table; changed worktrees/lockfiles alone no longer launch a Trace inspection.
- `full_pass` stops refreshing `.trace/find-signals.json`; old snapshots remain optional evidence and are not treated as current inventory.
- First inventory remains required for a configured project with no Item / Actions, but the coding-agent harness chooses the method.
- Supersedes the automatic SessionStart/full-pass find-signal behavior and helper-generated first-inventory facts in ADR-0059 and ADR-0060. The optional storage snapshot described in ADR-0053 remains available.
- `AGENTS.md` and the implementation guide describe the wider project-resource scope; general system monitoring remains out of scope.

## Supersedes

Supersedes the SessionStart signal-diff wake and automatic full-pass snapshot/inventory behavior in [ADR-0059](0059-collapse-discovery-full-record-only.md) and [ADR-0060](0060-trace-cli-path-helper.md). It does not remove `find-signals` or alter Trace's memory, consent, Trash, fingerprint or recovery safety contracts.
