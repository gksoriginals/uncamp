# Plugin simplification — 5 December 2026

Approved scope: replace structured memory events with resource-named Markdown; shrink operational state and MCP; remove obsolete runtime schemas, registry, project lifecycle execution tools and project CLI commands; simplify skills; make native cleanup agent-led with action/evidence receipts; discover persistent resources even when inactive; validate locally against the established contracts; commit and push once. The user explicitly waived backward compatibility and authorized replacing implementation-coupled tests. Existing local data is not removed or migrated.

## Implementation order

1. Replace memory with ordinary Markdown, content-hash optimistic concurrency, atomic writes and minimal revision snapshots. Keep references, user confirmation and conditions in prose.
2. Consolidate sessions: exact identities, decisions, completion evidence and automatic results. Require actual resolution before finishing. No durable heuristic matching or automatic memory creation.
3. Consolidate MCP records. Remove project Stop/Trash execution tools; keep path measurement and protections for the agent's approved native Trash action. Preserve exact-path consent, fingerprints, protected paths, opt-outs and worktree sharing.
4. Remove registry, unused schemas/helpers and project CLI paths. Preserve installer ownership, backups and conflict checks.
5. Update skills, PRD, engineering and interface docs; regenerate host surfaces.
6. Run focused tests, full unit/acceptance/sync/package checks and a live agent smoke in isolated projects against this build. Inspect action paths and machine state. Report sample limits, never infer release-wide reliability from a smoke test.
7. Review diff, commit and push once; watch that CI run. Stop the task-scoped keep-awake assertion at completion.

## Test contracts

Acceptance/safety: explicit user-confirmed keeps; no action on unrelated/shared/uncertain resources; exact-identity approval for irreversible native actions; exact-path disk approval and immediate fingerprint recheck; protected/tracked paths; worktree scope and opt-outs; concurrent writes; install idempotence, config backups and ownership.

Implementation-coupled tests for event IDs, correction chains, structured recommendations, monitoring/coverage/proposal events, registry serialization and removed CLI/tool shapes are replaced under this approved design. Replacement tests cover readable notes, multiple situations, stale/concurrent edits, revisions, forgetting, automatic results and native completion reports. No acceptance invariant is weakened to make tests pass.

## Verification

`npm test`, `npm run test:acceptance`, `npm run check:sync`, `npm pack --dry-run`; real agent smoke with saved preference retrieval/correction, explicit keep, stop, decoy untouched, and exact approved Trash move. Record current results separately from historical evals.

## Completion evidence

Implementation and local validation are recorded in [simplification validation](simplification-validation.md). The creation API omits `expected_hash`; revisions require the current content hash. A nullable creation field was removed after a real agent repeatedly supplied the string `"null"`. No compatibility layer or automatic migration was added.
