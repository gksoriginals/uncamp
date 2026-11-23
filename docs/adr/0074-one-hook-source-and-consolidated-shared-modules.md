# ADR-0074: One hook source and consolidated shared modules

> **Superseded note:** The `shared.diagnostics` and `shared.project_scope` compatibility shims are removed; manifest retirement still preserves old installed copies.

- **Status** Accepted
- **Date** 2026-11-23
- **Related** [ADR-0014](0014-v1-install-unit.md), [ADR-0051](0051-shared-trash-policy-and-host-plugins.md), [ADR-0073](0073-hook-owned-session-lifecycle.md)

## Context

Each host bundle and the repository's own Trace plugin carried hand-maintained copies of the lifecycle hooks. The project installer had a separate file list for the same adapters. A missing helper broke project hook imports until the installer repaired the copy. The shared implementation also spread related operations across 43 top-level modules, plus the package initializer. The first consolidation grouped runtime concerns, but usage adapters still crowded lifecycle orchestration and recorded category metadata sat beside storage measurement.

## Decision

Use `integrations/hooks/` for the hook scripts and `plugins/hooks-src/` for the four host configurations. The project installer and the bundle generator enumerate the same hook source directory. The repository's own Codex and Cursor hook configurations derive their command paths from the corresponding host configuration. The project and plugin rule text live in `plugins/rules-src/` where the generator uses them.

Keep generated host bundles in Git so marketplace consumers can install directly from a checkout. Generate the Trace-owned `.agents/` skill and plugin mirrors, `.codex/hooks.json`, and the two Trace Cursor files with the same command. `runtime/shared/VERSION` supplies plugin manifest versions and the Claude catalog entry. The shell installer refreshes the public bundles before copying. The app build scripts package the Swift app and resolve skills separately at runtime.

Consolidate around the runtime concerns below. The package initializer keeps its public exports. Earlier shipped hooks still import `shared.project_scope.skills_may_act` and `shared.diagnostics.append_diagnostic`, so those two modules re-export those symbols. Files with substantive implementations keep their names where older hooks also use them.

| Current module | Previous modules |
| --- | --- |
| `__init__` | `__init__` |
| `approvals` | `approvals`, `consent` |
| `core` | `file_lock`, `frontmatter`, `io`, `redact`, `schemas` |
| `coverage_ledger` | `coverage_ledger`, `diagnostics` |
| `storage` | `find_signals`, `footprint`, `space` |
| `resource_kinds` | `categories` |
| `hook_lifecycle` | `cli_session`, `health`, `hook_lifecycle` |
| `usage_tracking` | host usage adapters and Trace output accounting extracted from `hook_lifecycle` |
| `hook_queue` | `hook_queue`, `queue`, `queue_md` |
| `install_manifest` | `install_manifest` |
| `memory` | `decision_log`, `items`, `memory` |
| `preferences` | `preferences`, `project_mode`, `reconcile_hint`, `suppressions` |
| `project_root` | `index`, `project_root`, `project_scope` |
| `session` | `session_contract`, `session_identity`, `thresholds`, `usage` |
| `trash` | `rescue`, `safety`, `trash`, `trash_guards`, `trash_ledger`, `worktree_trash` |
| `wake` | `wake` |
| `workloads` | `darwin_processes`, `workloads` |
| `diagnostics` and `project_scope` | Older hook import shims |

## Consequences

CI and the unit suite verify generated files with `scripts/sync_plugins.py --check`. A protected checkout can generate a Git patch for `.agents/` and `.codex/` with `--out-patch`. Changes to the canonical sources and their generated files travel in the same review.

Project reinstall moves obsolete modules listed in the previous install manifest into a hidden archive inside the installed package. The archive preserves the old bytes, leaves the active import directory clear of retired modules, and is excluded from `tracectl doctor` inventory. Global reinstall retains the existing package replacement workflow.

The CLI entry points, runtime files and hook payload contracts still follow [ADR-0073](0073-hook-owned-session-lifecycle.md). This ADR replaces the hand-maintained copies and module boundaries. Category helpers remain re-exported from `storage` for import compatibility; new callers use `resource_kinds`. Usage checkpoint coordination remains in `hook_lifecycle`, while host parsing and output accounting live in `usage_tracking`.
