---
name: trace-session-end
description: At project-work end, stop session-owned workloads by default unless kept, record baseline and usage, and use Trash only with approval.
---

# Trace — session-end cleanup

Use the project-local command and exact host session ID supplied at SessionStart. Run `tracectl brief` and `tracectl formats` for the session, commands and input examples. Never invent a session ID. Without hook context, `brief` prints the ID and warns if the baseline opened late. On unconfigured or opted-out projects, leave Trace state alone. Linked worktrees share the primary checkout's `.trace/`.

## Before starting a long-running workload

Start it detached from the agent terminal in its own process group, with stdin closed and stdout and stderr redirected to `.trace/tmp`. Use your host's normal tools, such as Python `subprocess.Popen(..., start_new_session=True)` with redirected stdio or `nohup` with `setsid` where available. Immediately pass its live identity to `tracectl note-workload --session-id ID --file .trace/tmp/workload.json`. A detached workload needs that note so Trace can stop it even when it outlives its parent terminal. Use the formats command for fields. Session-owned workloads stop by default unless the user asked to keep them. Apply keep preferences to the whole workload. Keep all Trace JSON inputs and logs in `.trace/tmp`.

## At session end or when there are pending cues

1. Run `tracectl full-pass --project-root PATH` and walk the Item / Actions it returns. When the table is empty or the wake context requests first inventory, use the harness's tools to find and record actual project-work resources. Inspect any `setup_review_paths`, using the relevant diff and project context. Record separate findings with separate stable item IDs and anchors. Skip suppressed items.
2. Stop/SessionEnd normally closes the session and records the work. If the hook is absent or the harness has usage to supply, run `tracectl session-end --session-id ID` and pass `--tokens .trace/tmp/usage.json` for known input/output/total. A repeated close preserves stop receipts. Trace rechecks pid, start time and pgid before signalling and does not stop an unlinked candidate. Report an ownership gap in a short statement. The session-end note never ends in a question.
3. Follow clear disk approvals only after checking protected paths and identity. In `default`, exact path and fingerprint approval or a current yes is required for Trash. Use `tracectl consent-check --from-memory`, `tracectl rescue-paths` for unique paths and `tracectl trash-path` with consent and an expected fingerprint. `record_only` forbids Trash and tool-native removal. Use `tracectl trash-worktree` for an authorized whole linked worktree. Never use `git worktree remove`, permanently delete, empty macOS Trash, or treat `.trace/` as disposable.
4. Record actual resource changes and disk outcomes with `tracectl record`. The session receipt already records automatic stops and keeps. A stop does not claim reclaimed bytes. Preserve evidence, use `tool_removed` for verified tool-native removal and `moved` only for verified Trash. Use `tracectl formats` and the shared [cleanup outcomes](../trace-shared/cleanup-records.md) ([source contract](../shared/cleanup-records.md)).
5. If there is a pending reconciliation hint, consume it after walking every item. A mode flip gives no disk consent. Discuss uncertain disk actions in the harness during the walk and revise locked instructions with `decision_reasoning`. Keep a deferred note only at the user's request.

The harness chooses what to discover and how to take any authorized disk action. Session closure performs a single workload and footprint point check. No daemon, polling loop, or continuous monitoring is needed.
