

# AGENTS.md

Notes for coding agents working on Trace. Codex and Cursor read this file. The testing policy is not copied here.

## Product

Trace manages local resources used or created by project work and coding agents: stored artifacts, active workloads, and project setup that affects resource use. The goal is the Mac's idle baseline: when a coding session ends, the Mac is back to how it was before the session. Health is in scope; Trace is still not a system monitor or a whole-Mac cleaner. Trace MCP is the agent-facing interface; the native app uses the app-facing `tracectl` JSON contract. The product source of truth is `docs/prd.md`.

## Priorities

1. The skills come first: hygienic setup, session-end cleanup, and the memory writer. They are portable Agent Skills that share one set of schemas, scripts, and safety rules. They install into each host's own skills folder, with removable project instructions. Agents stop their exact, unkept workloads before their final answer. Retiring an obsolete resource in default mode requires explicit user approval for the exact action. Filesystem items go to Trash after protected-path and fingerprint checks.
2. The app comes second. Skills install for the whole agent by default, with a per-project opt-out. The app reads the project index and the per-project logs. It is the only writer of its database. A deeper run is on demand, with the agent the user picks, and it shows usage. Trace's context exposure and its share of host-reported usage are measured separately; this is not a token cap.

## Safety rules (non-negotiable)

- Move items to the Trash. Never delete permanently.
- Respect the never-delete list.
- Recheck the exact fingerprint immediately before an authorized retirement.
- Retire a resource only when current user instruction or current project research establishes the exact lifecycle action; unresolved evidence means no action. Session-owned processes stop at session end by default unless the user asked to keep them.
- Keep defaults conservative.

## Firm rules

Trace is early. Large changes are expected: treat everything outside these firm rules as a current guess you can replace freely, and update `docs/prd.md` when product behavior changes. Firm rules:

- The safety rules above.
- **Goal:** when a coding session ends, the Mac is back to its idle baseline. Token cost is shown, never capped; Trace has no token or time caps.
- **The harness judges, Trace supports.** Trace must work with any project resource. The coding agent uses project context, current evidence, project instructions and relevant documentation to identify a resource and choose the project's native lifecycle method, before the agent finishes. The agent performs the native action and records the verified outcome through MCP. Trace code holds generic safety checks, measurements, memory schemas and recordkeeping; it does not dispatch by resource kind or execute commands read from memory. Do not add hardcoded lists of process names, ports, cache paths, kinds, or "what counts as a dev server". Where Trace already knows a fact (a noted workload's identity, a measured path), it fills it in rather than asking the agent to retype it. Record verified reusable procedures in the project's Item / Actions memory with scope, sources, conditions and evidence.
- **Install:** whole-agent install with a per-project opt-out. The agent interface is skills, project instructions, and Trace MCP.
- **Storage:** local only, with split writers (the app is the only writer of its database; project memory is an append-only log under the project's `.trace/`).
- Evals first; Cursor, Codex and Claude Code first; local dogfood until M2; macOS 14; background work only while the app runs; the window app is the product shell (no menu bar companion). A Cursor model pin is a preference, not a gate.

## Testing policy

Read and follow `docs/agent-policy.md`. That file is the policy. This file does not restate it. It replaces the shorter testing rule that used to live in `agent.md`.

## Workflow

- Keep changes small and focused, and update `docs/prd.md` when behavior changes.
- Batch your fixes: finish all the changes, push once, and run CI once.

<!-- trace-rule:start v=2.0 -->
If you start a server, preview, watcher, container, or other process that outlives its command, even for a quick check, or run work that materially uses CPU, memory, or disk, note it with Trace MCP right after launch and use trace-session-end before your final answer, including for side steps.
<!-- trace-rule:end -->
