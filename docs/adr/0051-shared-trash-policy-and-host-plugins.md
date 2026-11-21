# ADR-0051: Shared Trash policy + Codex/Claude plugin install

- **Status:** accepted
- **Date:** 2026-11-21
- **Deciders:** Gopi
- **Related:** [ADR-0050](0050-product-shape-after-dogfood.md), [ADR-0014](0014-v1-install-unit.md)

## Context

Swift `TrashService` and Python `shared.trash` duplicated never-delete lists, Discovery gates, suppressions, and (only in Swift) linked-worktree / tracked-git skips. Fingerprints also diverged (Swift used size+mtime; Python used inode). Codex and Claude local plugins were not part of `install.sh` (Cursor only).

## Decision

1. **Python is the policy source of truth.** `trash_check.py` evaluates a candidate; the app calls it before `FileManager.trashItem`. Skills use the same guards inside `move_to_trash`. Reason codes stay identical (`discovery-only`, `linked-worktree-agent-enact`, `tracked-or-dirty-source`, …).
2. **Fingerprint format matches `skills/shared/safety.py`** in Swift (`dir|file` + inode + mtime_ns + …). Confirm-time rechecks across app and skills use one identity.
3. **Installer package replacement** still skips project Discovery/git guards (`enforce_git_guards=False`).
4. **Host plugins:** Cursor → `~/.cursor/plugins/local/trace`. Codex and Claude → sync `plugins/marketplaces/trace` to `~/.trace-plugins/marketplace` (outside `~/.trace/` so installer Trash is not blocked as Trace state) and register `trace@trace-local` via their CLIs when available. Project enqueue hooks from `install_project.py` remain the reliable hook path.

## Consequences

- App Trash fails closed to a local Swift fallback only when Python check is missing.
- Prior dogfood journal fingerprints from the old Swift format may need a fresh confirm.
- `install.sh --host all` installs Cursor + Codex + Claude plugin surfaces.

## What would change it

A sandboxed app build that cannot spawn `python3`, or host CLIs that refuse local marketplaces — then ship a generated JSON policy bundle into the app resources instead of a process call.
