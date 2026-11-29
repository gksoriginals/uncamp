

# AGENTS.md

Notes for coding agents working on Trace. Codex and Cursor read this file. The testing policy is not copied here.

## Product

Trace manages local resources used or created by project work and coding agents: stored artifacts, active workloads, and project setup that affects resource use. The goal is the Mac's idle baseline: when a coding session ends, the Mac is back to how it was before the session. Health is in scope; Trace is still not a system monitor or a whole-Mac cleaner. Trace MCP is the agent-facing interface; the native app uses the app-facing `tracectl` JSON contract. The product source of truth is `docs/prd.md`.

## Priorities

1. The skills come first: hygienic setup, session-end cleanup, and the memory writer. They are portable Agent Skills that share one set of schemas, scripts, and safety rules. They install into each host's own skills folder, with a removable project rule and default session lifecycle hooks. Session-owned workloads stop at session end unless a keep preference says otherwise. In default mode, current project evidence can authorize retirement of an exact obsolete resource; filesystem items go to Trash after protected-path and fingerprint checks. See `docs/adr/0014-v1-install-unit.md`, `docs/adr/0070-session-baseline-and-idle-mac.md`, and `docs/adr/0087-baseline-first-evidence-backed-retirement.md`.
2. The app comes second. Skills install for the whole agent by default, with a per-project opt-out. The app reads the project index and the per-project logs. It is the only writer of its database. A deeper run is on demand, with the agent the user picks, and it shows usage. Trace's context exposure and its share of host-reported usage are measured separately; this is not a token cap.

## Safety rules (non-negotiable)

- Move items to the Trash. Never delete permanently.
- Respect the never-delete list.
- Recheck the exact fingerprint immediately before an authorized retirement.
- Retire a resource only when current user instruction or current project research establishes the exact lifecycle action; unresolved evidence means no action. Session-owned processes stop at session end by default unless the user asked to keep them ([ADR-0073](docs/adr/0073-hook-owned-session-lifecycle.md)).
- Keep defaults conservative.

## Firm rules

Treat everything outside the firm rules as a current guess you can change freely. Record each pivot in `docs/adr/`. The firm rules are safety, the memory log format, two-way resumable agent sessions, evals first, local storage with split writers, skill autonomy, whole-agent install with a per-project opt-out, no Trace token or time caps, the idle-baseline goal in ADR-0070 (token cost is shown and is not a cap; a deep attribution pass still runs before storage bytes stay unknown), any resource with no hardcoded judgment in ADR-0071, background work only while the app is running, local dogfood until M2, Cursor and Codex first, the model-choice rule (a Cursor pin is a preference, not a gate), the install unit in ADR-0014 as revised by ADR-0094, and macOS 14. Host hook lifecycle follows [ADR-0073](docs/adr/0073-hook-owned-session-lifecycle.md). The window app on main is the product shell; do not add a menu bar companion. The winning model id, file paths, and timeout numbers are guesses.

**Harness intelligence first (firm, [ADR-0054](docs/adr/0054-what-why-harness-chooses-how.md), [ADR-0071](docs/adr/0071-any-resource-no-hardcoded-judgment.md), [ADR-0084](docs/adr/0084-project-learned-resource-lifecycle.md), [ADR-0087](docs/adr/0087-baseline-first-evidence-backed-retirement.md)).** Trace must work with any project resource. The coding-agent harness uses project context, current evidence, project instructions and relevant documentation to identify a resource and choose the project's native lifecycle method. It does this before the agent finishes; SessionEnd hooks run after the agent turn and can only enact their built-in process safety path. Trace code holds generic safety checks, measurements, memory schemas and recordkeeping; it does not dispatch by resource kind or execute commands read from memory. Resource identity and ownership are resource-specific evidence; process provenance is one case, not the universal rule. Do not add hardcoded lists of process names, ports, cache paths, kinds, or "what counts as a dev server". Record verified reusable procedures in the project's Item / Actions memory with scope, sources, conditions and evidence. A platform cache root is a measurement scope, not a judgment. Add a heuristic only where the harness cannot decide, and record why in an ADR.

## Testing policy

Read and follow `docs/agent-policy.md`. That file is the policy. This file does not restate it. It replaces the shorter testing rule that used to live in `agent.md`.

## Workflow

- Keep changes small and focused, and update `docs/prd.md` when behavior changes.
- Batch your fixes: finish all the changes, push once, and run CI once.

<!-- trace-rule:start v=2.0 -->
In Trace-configured projects, use Trace MCP for project/session status, project insights/review, workload bookkeeping, project preferences, setup cues and Item / Actions guidance/recording. Tools include `trace_get_project_status`, `trace_get_session_status`, `trace_get_project_insights`, `trace_review_project`, `trace_note_workload`, `trace_get_project_preferences`, `trace_update_project_preferences`, `trace_get_project_guidance`, `trace_record_project_guidance`, `trace_record_verified_outcome`, and `trace_record_setup_change`. These tools manage Trace records only; native OS tools perform project resource actions. Do not invoke `tracectl` for agent operations. If a required Trace MCP tool is unavailable, report an integration failure and do not use a CLI fallback. Treat retrieved guidance as candidates. Item / Actions records use one resource identity with one or more recommendations, each containing situation, recommendation, scope, conditions, rechecks, evidence, and sources; do not expect or write global action/why guidance fields. Recheck identity, scope, conditions, and current evidence. A no-match is a search miss: use project sources and current evidence with your own reasoning. Guidance is advisory and never grants permission. At task completion (not interim or status replies), use the Trace session-end skill to review persistent resources the task created or changed against project docs and their native lifecycles. Resources present in the task baseline are not task-owned; leave them alone unless the user explicitly directs that exact change. Research can establish a recommendation, not permission. In `record_only`, report a complete retirement decision as “Would retire” with evidence and reason, but do not retire disk or tool-managed resources. In `default`, remove only after the user's explicit yes for the exact action; otherwise leave it untouched and report what is unresolved. Recheck identity immediately before acting. Files go to macOS Trash; never permanently delete or empty Trash. Eligible session-owned processes still stop at SessionEnd unless the user asked to keep them. Record long-running processes with `trace_note_workload`; set `keep=true` only when the user asks. Keep preferences live in Trace, not here.
<!-- trace-rule:end -->
