# ADR-0083: Lean session start

- **Status:** accepted
- **Date:** 2026-11-24
- **Deciders:** Gopi

## Context

Live runs on Nov 24 showed the SessionStart wake (about 1.6–2.1 KB, with a first-run inventory request and brief/formats pointers) led agents to rediscover what they already knew. Cursor made 18–30 Trace calls per fresh clone (doctor, `--help`, formats), and Trace context reached 102k tokens at p90. The SessionEnd snapshot and diff already stop session-owned processes without agent help (G2, G3).

## Decision

SessionStart emits one fixed line, the same for every host: if you start a process that keeps running, record its PID with `note-workload` (add `"keep": true` only when the user wants it kept). There is no inventory, help, doctor, status, brief or formats prompt at start. `note-workload` fills the process start time and group from the process table. SessionEnd's snapshot and diff are the process-only fallback for eligible unrecorded processes. Other resources must be reviewed by the harness before its final reply, following [ADR-0084](0084-project-learned-resource-lifecycle.md). Keep preferences stay in Trace's records; agent memory files (AGENTS.md, CLAUDE.md, Cursor rules) get one pointer line. This replaces the first-run inventory wake of [ADR-0059](0059-collapse-discovery-full-record-only.md) and the wake copy of [ADR-0054](0054-what-why-harness-chooses-how.md); `full-pass` and the Item / Actions commands remain for explicit use.

## Consequences

Trace context per session is the line (about 340 B) plus one small call. Storage behaviour is unchanged. Item / Actions inventory now happens only when the user or app asks for it.

## What would change it

Live sessions where SessionEnd's diff misses or wrongly stops a workload that an agent note would have caught.
