# ADR-0056: Plugin refresh, one wake-up source, fingerprint totals, worktree uniqueness

- **Status:** accepted
- **Date:** 2026-11-21
- **Deciders:** Gopi
- **Related:** [ADR-0051](0051-shared-trash-policy-and-host-plugins.md), [ADR-0052](0052-drain-worktree-local-rules.md), [ADR-0053](0053-find-rescue-consent-space-fingerprints.md), [ADR-0054](0054-what-why-harness-chooses-how.md)

## Context

Dogfood and a live external review at `c1b6004` showed: Claude kept a cached Trace plugin at `1.0.0` with broken `${PLUGIN_ROOT}` hooks after marketplace updates; project hooks and plugin hooks both enqueued on every Stop; deep directory fingerprints digested only the first 4,096 entries so late edits could keep standing consent; `trash_worktree` treated a worktree `.env` as safe when the path existed in primary (ignoring content) and treated lsof timeouts as “nobody”; `find_signals` wrote snapshots without a diff, so Full always walked the whole table.

## Decision

1. **Plugin version + install refresh.** Bump Trace plugin manifests to `1.1.0`. `scripts/install-skills.sh` uninstalls then reinstalls `trace@trace-local` (falls back to `plugin update`) so caches pick up hook-path and version changes.
2. **One wake-up source per Claude host.** When the Claude Trace plugin is installed, `install_project` strips project Trace enqueue hooks from `.claude/settings.local.json`. Otherwise it installs project hooks with explicit `--event` / `--host`. Drain collapses duplicate wake rows for the same session cue (`hook_queue._dedupe`). Eval fixtures set `TRACE_FORCE_PROJECT_HOOKS=1` so round-trips still exercise project hooks.
3. **Fingerprint totals.** Directory digests still sample up to 4,096 entries for detail, and always fold whole-tree `entries` / `bytes` / `newest` / `sampled` into the hash (Python and `Fingerprint.swift`). Edits past the sample cutoff invalidate consent.
4. **Worktree checks.** Unique-ignored compares file content digests with the primary (secrets-first sample up to 400). Unpushed commits against a remote default block; local-only repos are `n/a`. `lsof` timeout or failure is `unknown` and blocks. Hold generalized check-pipeline / Docker mounts / regenerable registry for a later ADR.
5. **`find_signals --diff`.** Compare the current snapshot with the last on-disk capture (lockfiles added/removed/changed, worktrees, grown / new-large sizes). Unchanged diffs may skip a Full walk; never imply Trash consent.

## Deferred (follow-ups, not this ADR)

- **H** Eval reference drivers calling shared helpers; live host cells for Full + coverage.
- Full check pipeline (pass/block/unknown) shared by all resource kinds.

**Superseded / closed in [ADR-0057](0057-coverage-ledger-trash-risk-harness-tools.md):** B (cue-to-run ledger), G (Trash only-copy risk). **E** reframed: no Trace store adapters — harness chooses tool-native how (ADR-0054).

## Consequences

- Installs after this change refresh Claude plugin caches when version bumps.
- Duplicate Stop rows from dual hook sources stop for Claude when the plugin is present; drain still dedupes leftovers.
- Standing consent for large trees tracks late edits via totals.
- Worktree removal is stricter on unique env content and unknown consumer/unpushed status.
- Signal diffs give Full a cheap “nothing changed” short-circuit without changing safety rules.

## What would change it

Evidence that plugin hosts ignore version bumps, that totals miss a class of silent identity change, or that one wake-up source drops SessionEnd coverage on a host — then revisit refresh, digest, or hook wiring.
