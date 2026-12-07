# Abstraction audit

Updated 7 December 2026 after reviewing the current implementation. The agent judges; code supplies mechanics. Backward compatibility was explicitly waived. [PRD](prd.md) defines behavior; [plan](simplification-plan.md) defines the work and test replacements.

| Module | Responsibility |
| --- | --- |
| `memory.ts` | Plain Markdown catalogue/read/write, hash checks, revision snapshots, redaction |
| `session.ts` | Exact noted identities, task decisions, completion evidence, verified closure and read-only previous-session discovery by default |
| `trash.ts` | Fingerprinting and installer-owned Trash mechanics |
| `preferences.ts` | Configuration and explicit user protections, atomic updates |
| `projectRoot.ts` | Canonical project/worktree root and opt-out/configured checks |
| `core.ts` | Atomic writes, file locks, safe state paths, filesystem aliases and redaction |
| `mcp/server.ts` | Compact agent interface; records open-ended agent actions and agent-reported verification, and exposes exact-path fingerprint measurement |
| `lifecycleHooks.ts` | Passes the host conversation ID as SessionStart context and passively logs structural PostToolUse/afterShellExecution execution breadcrumbs; does not infer task completion, classify or act on resources |
| `setup.ts`, `install/`, `cli*.ts`, `scripts/sync.ts` | Host installation, backups, ownership, plugin generation; install/uninstall/MCP only |
| `plugin/skills/`, `rules/` | When to act, project investigation, native lifecycle reasoning and memory relevance |

Removed: event-schema engine, guidance event projection, correction graphs, standing approvals, resource identity hashes/kind/port matching, separate agent-written outcome events, project registry, monitoring/coverage/proposal schemas and project CLI subcommands. Lifecycle hooks only pass the host conversation ID on SessionStart and passively append redacted structural execution breadcrumbs (`PostToolUse` / `afterShellExecution`) for task-end discovery; they do not prompt for review, inspect task resources, or discover, classify, decide or operate on resources. There is no app or whole-Mac probe.

Noting a resource returns identity only. The agent reuses applicable task knowledge and fetches a catalogue or note only when missing/changed. Historical discovery returns paginated summaries preserving keep confirmations; full records are fetched explicitly. Native memories already supplied by the harness are discovery hints, not another store or permission source. No code parses guidance into keep/stop or runs commands from it. Closed tasks link to distinct successors without another registry; immutable receipts and unfinished tasks survive same-chat work and reconnects. First-time assessment can consult native harness memories through supported features as discovery leads. Session decisions do not automatically become permanent preferences. Action results are stored in the session, not duplicated as memory events.

Retained protections are intentional: installer manifests and backups, config ownership/conflict checks, project/worktree boundaries, opt-outs, user protections, never-delete checks, path fingerprints, atomic writes, stale-write rejection and secret redaction. Project-native lifecycle and Trash actions are performed by the coding agent; uncamp records the action and verification evidence. No automatic resource retirement or history pruning.
