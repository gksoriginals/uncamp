# AGENTS.md

Notes for coding agents working on Trace. Codex and Cursor read this file. The testing policy is not copied here.

## Product

Trace manages local resources used or created by project work and coding agents: stored artifacts, active workloads, and project setup that affects resource use. The goal is the Mac's idle baseline: when a coding session ends, the Mac is back to how it was before the session. Health is in scope; Trace is still not a system monitor or a whole-Mac cleaner. `tracectl` is the single source of truth and the app is a UI over it. The product source of truth is `docs/prd.md`.

## Priorities

1. The skills come first: hygienic setup, session-end cleanup, and the memory writer. They are portable Agent Skills that share one set of schemas, scripts, and safety rules. They install into each host's own skills folder, with a removable project rule and default session lifecycle hooks. Session-owned workloads stop at session end unless a keep preference says otherwise. Disk deletion still asks, and may skip the question only for an exact item the user already approved. See `docs/adr/0014-v1-install-unit.md` and `docs/adr/0070-session-baseline-and-idle-mac.md`.
2. The app comes second. Skills install for the whole agent by default, with a per-project opt-out. The app reads the project index and the per-project logs. It is the only writer of its database. A deeper run is on demand, with the agent the user picks, and it shows usage. Trace's own token overhead has a target (G5: at most 50k per session at p90, tracked apart from the host's tokens); it is not a cap on the host agent's work.

## Safety rules (non-negotiable)

- Move items to the Trash. Never delete permanently.
- Respect the never-delete list.
- Check the fingerprint again when the user confirms, before acting.
- Never remove anything without the user's explicit yes. One exception: processes a session started are stopped at session end by default unless the user asked to keep them ([ADR-0073](docs/adr/0073-hook-owned-session-lifecycle.md)); disk removal always needs a yes.
- Keep defaults conservative.

## Firm rules

Treat everything outside the firm rules as a current guess you can change freely. Record each pivot in `docs/adr/`. The firm rules are safety, the memory log format, two-way resumable agent sessions, evals first, local storage with split writers, skill autonomy, whole-agent install with a per-project opt-out, no Trace token or time caps, the idle-baseline goal in ADR-0070 (token cost is shown and is not a cap; a deep attribution pass still runs before storage bytes stay unknown), any resource with no hardcoded judgment in ADR-0071, background work only while the app is running, local dogfood until M2, Cursor and Codex first, the model-choice rule (a Cursor pin is a preference, not a gate), the install unit in ADR-0014 (skills, rule, lifecycle hooks, plugin bundle, no MCP), and macOS 14. Host hook lifecycle follows [ADR-0073](docs/adr/0073-hook-owned-session-lifecycle.md). The window app on main is the product shell; do not add a menu bar companion. The winning model id, file paths, and timeout numbers are guesses.

**Harness intelligence first (firm, [ADR-0054](docs/adr/0054-what-why-harness-chooses-how.md), [ADR-0071](docs/adr/0071-any-resource-no-hardcoded-judgment.md)).** Trace must work on any resource. Nothing is hardcoded. The coding agent harness uses its own intelligence and web research to figure out what a resource is and how to deal with it, then acts the Trace way (safety boundaries, Trash plus approval for disk, stop-by-default for session-owned workloads, identity rechecks, recording). Trace code holds only safety checks, measurements (baseline readings, health score math, footprint sizes) and recordkeeping. Every judgment (what counts, what is session-owned, what to stop or keep, what a leftover is) belongs to the coding agent harness, informed by provenance (the session started it, or it was absent from the session-start baseline and started on or after session start with cwd under the project) and memory. Do not add hardcoded lists of process names, ports, cache paths, kinds, or "what counts as a dev server". A platform cache root is a measurement scope, not a judgment. Add a heuristic only where the harness cannot decide, and record why in an ADR.

## Testing policy

Read and follow `docs/agent-policy.md`. That file is the policy. This file does not restate it. It replaces the shorter testing rule that used to live in `agent.md`.

## Workflow

- Keep changes small and focused, and update `docs/prd.md` when behavior changes.
- Batch your fixes: finish all the changes, push once, and run CI once.

<!-- trace-rule:start -->
## Trace

Use Trace's hygienic setup, session-end cleanup and memory writer for project-work resource changes. Linked worktrees share the primary checkout's `.trace/`. Find, decide and record Item / Actions. Read `.trace/preferences.json`. Session-owned workloads stop by default unless kept. Disk Trash needs a yes or exact path and fingerprint approval. `record_only` forbids removal. Use the project-local CLI and exact session ID from SessionStart. Run `tracectl brief` and `tracectl formats` for commands and JSON. Keep Trace inputs and logs in `.trace/tmp`. Walk locked Item / Actions, honor suppressions and recheck identity before acting. Ask in the coding harness when ownership or disk consent is unclear. Use /trace for the table. Hooks measure and close the session. The harness chooses resource discovery and any approved disk action. Preserve history and protected paths. The user empties macOS Trash.
<!-- trace-rule:end -->
