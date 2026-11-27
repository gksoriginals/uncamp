# ADR-0073: Host hooks own the Trace session lifecycle

> **Agent interface update:** References below to `tracectl brief` and `tracectl formats` describe the former agent workflow and are superseded by [ADR-0094](0094-situation-based-shared-project-guidance.md). Host hooks remain outside MCP and use shared runtime code directly.

- **Status:** accepted
- **Date:** 2026-11-22
- **Deciders:** Gopi
- **Supersedes:** enqueue-only session lifecycle hooks in ADR-0014, ADR-0063 and ADR-0070. ADR-0054, ADR-0071 and ADR-0072 still govern resource judgment.

## Context

The live re-test of `6ac903b` found baselines taken after setup, a headless server whose workload note used a different ID from the end hook, and a short measurement window labeled back to baseline. Codex also emitted rows tagged with two hosts. Installer handoff reduced another project's distinct Stop and SessionEnd rows to one. Agents read implementation files to discover input shapes and could pick up an older global CLI.

## Decision

SessionStart captures the process baseline and initial footprint before returning the host session ID and project CLI path in context. The identity contract accepts `session_id`, `conversation_id`, or `thread_id` in that order, with camelCase and nested `id` forms. Without a start hook, session commands use the host identity from the environment or a local ID based on process-session identity. They record `late_open` and print a warning. The host ID wins over a CLI alias when there is a host binding. Identity resolution never assumes a single active session for the project.

**Stop is a usage checkpoint only.** It records the cue and host/Trace usage so far, but never stops workloads. SessionEnd owns teardown: it stops noted and verified session-owned workloads (unless kept), scores the baseline, and writes the session receipt. Safety net: if a host never sends SessionEnd, the next SessionStart or full-pass in that project closes any earlier open session whose host process anchor is gone (identity recheck), marking it `late_close` with a reason.

Stop and SessionEnd hand work to a detached, one-shot worker. Repeated requests share a session lock, preserve the stop receipt, and can enrich usage. The session records which workloads stopped or stayed, and successful completion marks matching cues handled in the inbox. Queue transfer writes to the inbox first and atomically rewrites each queue under its lock. Deduplication uses the event the host actually supplied, project, session identity and timestamp bucket. The Codex marketplace overlay selects Codex hook configuration explicitly. Codex exports Claude plugin variables for compatibility, so those variables alone do not identify Claude. [Codex plugin packaging](https://developers.openai.com/plugins/build/plugins)

Workload ownership comes from a harness note or process ancestry plus start time, cwd and baseline evidence. A detached or ambiguously attributed process needs a note. Signals require a fresh pid, start time and pgid check. Trace excludes its own helper lineage and unlinked processes that have unreadable cwd or OS-parent and system-executable evidence. Keep preferences apply to the owned tree and process group. This work neither reviews storage consent nor acts on disk.

Late and short windows have partial health with a reason and no numeric score. Storage, resident memory and CPU growth must exceed both a relative and an absolute noise threshold. User-owned temporary entries created or changed during the window are footprint candidates. Usage comes from numeric host fields, a host-supplied transcript, or CLI input. Missing usage has an explicit status and reason.

## Consequences

Trace needs no monitor or extra model turn at teardown. The harness still discovers resources, notes detached workloads through MCP, maintains Item / Actions and governs disk cleanup. The former helper CLI examples are retired by ADR-0094. Project wiring keeps `.trace/tmp` for runtime inputs and logs. `doctor` compares installed content and the native app/installer CLI against the installation manifest and available source. Older session records remain readable.

CLI output receipts bind to the host session when its exact ID resolves, or to the only open session in the project. If neither resolves, receipts go to a separate unattributed log rather than creating a synthetic session. `session-status` defaults to the host-bound or most recent project session and reports the unattributed receipt count. Footprint reliability only becomes partial when an incomplete measurement is attributable to the session; unrelated unknown-start paths remain context.

## What would change it

A host that cannot provide a usable session identity or execute a lifecycle hook, or process evidence that links an unrelated workload to a session, would require revisiting the adapter or ownership proof.
