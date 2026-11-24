# ADR-0031: Check session resources before completion

Date: 15 November 2026. Status: accepted (requested fix).

## Context and evidence

During the Ask removal task, Stop hooks appended hints but the agent completed without presenting the remaining test fixtures or completing the installation replacement flow. The installed cleanup skill matched source. An enqueue hint did not prove a completed review. Memory recorded broad build reuse without exact accounting for the leftover fixtures.

## Decision

Keep hooks enqueue-only and do not block Stop or start paid work from hooks. At the first storage action, skills and the project rule require an exact resource inventory in the agent's task checklist. Before the final response, the agent performs the scoped review and runs the session-end skill's read-only `check_review.py`. It checks supplied paths plus paths recorded during that session against current exact-path memory outcomes. Old Keep records, type-level summaries and broad parent-directory outcomes cannot settle newly tracked children. Missing or stale accounting returns exit 2.

The checker uses existing version-1 memory and Decide-later files; no new store, daemon, MCP or app database writer. A pending choice counts as accounted for only with a matching session/project/artifact and evidence-linked open/planned/deferred Decide-later entry. It remains outstanding cleanup, never approval or saved bytes. Unanswered chat approval requests are persisted for the app decision bell and mentioned briefly to the user. Automatic app refresh imports them without a model call. This is an in-app indicator, not an operating-system notification.

Reuse explicit consent only while it covers the exact path and operation; recheck consumers, protections and fingerprint at action time. Familiarity and past outcomes do not create recurring permission. Never wait for a hook to write memory.

## Alternatives and limits

Rejected hook-driven cleanup and forced model continuation: they violate the enqueue-only contract and could act after consent changes. Stronger wording alone leaves no observable accounting check. The helper is a deterministic check of supplied records, not proof that an agent inspected consumers or that every resource was inventoried. Host adherence still needs live evaluation; these tests do not establish a reliability rate. No automatic removal is added.

## Verification plan

Acceptance cases: missing review; old-session Keep; new artifact after Keep; a separately tracked child; omitted path discovered from memory; unanswered consent without/with an app queue item; uncertain ownership queued without inventing a verified proposal; failed/recreated move; valid recorded move; source and installed helper layouts. Existing hook tests preserve non-blocking enqueue-only behavior and source/plugin parity. The current `TraceStoreChecks` covers import and resolution of pending decisions using the CLI status contract. Run the shared Python tests, `python3 scripts/check-app.py`, and a Release build. No existing behavioral expectations are weakened.

## Observed results

Current-check update: the former standalone `RefreshChecks`, `ItemUpdateChecks`, `ItemTableChecks`, `ProjectModeChecks`, and `DiscoveryDismissChecks` depended on the removed Markdown-backed app model or duplicated settings behavior instead of exercising production code. They were replaced by `scripts/check-app.py`, which compiles current app sources and checks the CLI-backed TraceStore, ItemMemoryUpdate, decision queue, refresh-error handling, and Activity summary contracts. The shared Python suite continues to verify the CLI memory and project-preference contracts.

15 November 2026: all 26 shared tests passed (12 new session-review cases and 14 existing checks). RefreshChecks passed including pending-chat queue import and resolution; ActivityChecks passed. Release installation completed successfully. Native receipts in `build/session-review-install.log` show the previous Products directory and `/Applications/Trace.app` moved to Trash before replacement. Both installed host skill copies and the project rule were refreshed in place; Stop-hook configurations were unchanged.

The installed checker first returned exit 2 for unaccounted build/app paths. After scoped inspection and current outcomes, it returned exit 0 with no unreviewed paths and three pending-consent test folders (48 KiB allocated total). Native accessibility inspection of the running `/Applications/Trace.app` showed a decision-bell count of 3 and all three pending choices in the popover. No pending test folder was removed. This is one observed session, not a measured model-adherence rate. The full completion report is `build/session-review-completion.json`.
