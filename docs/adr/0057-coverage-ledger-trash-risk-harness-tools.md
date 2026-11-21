# ADR-0057: Cue-to-run coverage, Trash only-copy risk, harness-owned tool cleanup

- **Status:** accepted
- **Date:** 2026-11-21
- **Deciders:** Gopi
- **Related:** [ADR-0053](0053-find-rescue-consent-space-fingerprints.md), [ADR-0054](0054-what-why-harness-chooses-how.md), [ADR-0056](0056-plugin-refresh-hook-dedupe-fingerprint-totals.md)

## Context

The external review deferred four follow-ups. Product clarification:

- **E (store adapters)** was the wrong frame. Trace must not ship Docker/cache/DerivedData adapter tools. ADR-0054 already says the coding agent harness chooses how; Trace nudges what/why and records `tool_removed` after measuring.
- **B (cue-to-run)** is needed for observability: hooks enqueue, but nothing recorded whether a skill pass followed.
- **G (Trash only-copy risk)** should ship: unique content that only lives in macOS Trash must be visible before the user empties Trash. Trace still never empties Trash.
- **H (eval reference rewire + live cells)** stays deferred.

## Decision

1. **No Trace store adapters.** Docker, package caches, DerivedData, and similar tool-native storage are enacted by the harness when nudged. Skills and Item / Actions state the outcome; record `cleanup.outcome: tool_removed` with `cleanup.tool` and measured byte deltas. Do not add a Trace adapter interface for these stores.
2. **Cue-to-run ledger** at `.trace/coverage-ledger.jsonl`. Hooks append a fail-open `cue` (pending). `full_pass` records a `pass` / `cue_follow` for drained session ids. `coverage_report.py` / `full_pass` `coverage` summarize pending vs followed. Pending cues are the miss signal.
3. **Trash risk ledger** at `.trace/trash-ledger.jsonl`. `trash_path` appends each move with `only_copy_in_trash` (default true when no matching fingerprint under `.trace/rescue/`) and `rescued_copy_kept`. Optional cleanup memory fields and Home copy surface “Only copy is in the Trash…”. `trash_risks.py` / `full_pass` list open risks.

## Consequences

- Observability for “sessions ended without a Trace pass” without changing enqueue-only hook safety.
- Unique Trash risk is visible in helpers, full_pass, memory, and Home activity — emptying Trash remains the user’s job.
- E is closed as “harness how,” not a backlog of Trace tools.
- Eval live coverage cells (H) can later read this ledger; not required to ship B/G.

## What would change it

Evidence that harnesses cannot enact tool-native cleanup without Trace adapters, or that only-copy detection false-positives block dogfood — then narrow defaults or add thin measure helpers without owning Docker/cache APIs.
