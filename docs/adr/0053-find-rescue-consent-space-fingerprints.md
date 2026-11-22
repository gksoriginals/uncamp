# ADR-0053: Find signals, rescue, exact consent, space accounting, deep fingerprints

- **Status:** accepted
- **Date:** 2026-11-21
- **Deciders:** Gopi
- **Related:** [ADR-0002](0002-locked-product-decisions.md), [ADR-0010](0010-report-only-channel.md), [ADR-0026](0026-no-in-app-restore.md), [ADR-0049](0049-full-plugin-enact-loop.md), [ADR-0051](0051-shared-trash-policy-and-host-plugins.md), [ADR-0052](0052-drain-worktree-local-rules.md)

## Context

Dogfood left open: no cheap find help, no rescue-before-remove, space accounting that stopped at Trash, kind locks acting like standing Trash permissions, shallow directory fingerprints, and no Full-loop eval path for live Claude.

## Decision

1. **Find signals (facts only):** `find_signals.py` records worktree list, top folder sizes, lockfile hashes, and `docker system df` into `.trace/find-signals.json`. No propose/Trash/decide logic.
2. **Rescue before remove:** `rescue_paths.py` copies candidates under `.trace/rescue/<stamp>/` before Trash. Not macOS Trash restore (ADR-0026). Emptying Trash remains the user's job.
3. **Exact-item standing consent:** `consent_check.py` / `shared.approvals` skip ask only for the same absolute path **and** fingerprint. Kind-scoped Item / Actions is policy, not a blank check for new paths (ADR-0002).
4. **Honest space accounting:** cleanup receipts may carry `bytes_moved_to_trash` and `free_space_*` separately. `trash_path.py` returns an `account` object. New outcome `tool_removed` (with `cleanup.tool`) covers docker/tool-native removals that never hit Trash.
5. **Deep directory fingerprints:** directory identity includes a bounded content digest of child paths/sizes/mtimes (Python + Swift aligned). Prior shallow fingerprints are obsolete on next confirm.
6. **Live Claude Full-loop evals:** eval harness already supports `--agent claude`; add Full-loop cases and document the run command. Claude remains a later adapter for product gates (ADR-0002); live runs are available for dogfood and explicit cells.

## Consequences

- Agents get cheap change detection without a coded find oracle.
- Unique files can be preserved under Trace state before Trash.
- Kind locks no longer silently authorize new paths.
- Home/receipts can show moved vs free-space without pretending Trash emptied the disk.
- Confirm-time rechecks catch deep folder edits.

## What would change it

Evidence that the bounded directory digest is too slow on huge trees — then lower caps or sample. A recovery design for tool-native actions — then graduate some `tool_removed` classes out of report-only.
