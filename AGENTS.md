

# AGENTS.md

Notes for coding agents working on uncamp. Codex and Cursor read this file. The testing policy is not copied here.

## Product

uncamp helps coding agents leave the Mac the way they found it: workloads, stored artifacts and setup changes that their work creates. It is only a harness plugin: skills, agent rules, a small MCP server, and the harness's own UI. There are no hooks, no macOS app and no CLI. uncamp is not a system monitor or a whole-Mac cleaner. The product source of truth is `docs/prd.md`; `docs/abstraction-audit.md` records what uncamp's code may still decide.

## Priorities

1. The skills come first: hygienic setup, session-end, and the memory writer. When the agent first meets a resource it decides what should happen to it once the work is done, from per-project memory or its own investigation, records that decision in memory, and follows it before its final answer. Retiring anything on disk in default mode requires explicit user approval for the exact path. Files go to Trash after protected-path and fingerprint checks.
2. `npx uncamp install` (or `node dist/cli.js install`) installs for the whole agent, with a per-project opt-out. The harness presents everything. uncamp's context cost is measured by the eval runner; there is no token cap.

## Safety rules (non-negotiable)

- Move items to the Trash. Never delete permanently.
- Respect the never-delete list.
- Recheck the exact fingerprint immediately before an authorized retirement.
- Retire a resource only when current user instruction or current project research establishes the exact lifecycle action; unresolved evidence means no action. Never assume a keep: a resource stays after the task only when the user explicitly asked, or a memory entry the user confirmed says so.
- Keep defaults conservative.

## Firm rules

uncamp is early. Large changes are expected: treat everything outside these firm rules as a current guess you can replace freely, and update `docs/prd.md` when product behavior changes. Firm rules:

- The safety rules above.
- **Goal:** when a coding task ends, what it started is handled the way the user wants. Token cost is measured, never capped.
- **The harness judges, uncamp supports.** uncamp must work with any project resource. The coding agent uses project context, current evidence, project instructions and relevant documentation to identify a resource and choose the project's native lifecycle method, before the agent finishes. The agent performs the native action and records the verified outcome through MCP. uncamp code holds only mechanics: clean process stops with identity checks, safe Trash moves, memory reads and writes, and install plumbing. It does not decide what to keep or stop, does not dispatch by resource kind and does not execute commands read from memory. Do not add hardcoded lists of process names, ports, cache paths, kinds, or "what counts as a dev server", in code or in skills; describe principles instead. Where uncamp already knows a fact (a noted workload's identity, a measured path), it fills it in rather than asking the agent to retype it. Record verified reusable procedures in the project's Item / Actions memory with scope, sources, conditions and evidence.
- **Install:** `uncamp install` (`src/setup.ts`), whole-agent with a per-project opt-out. The agent interface is skills, project instructions, and uncamp MCP. No hooks.
- **Storage:** local only; project memory is an append-only log under the project's `.uncamp/`.
- Evals first; Cursor, Codex and Claude Code first; local dogfood until M2; macOS 14; harness-native presentation. A Cursor model pin is a preference, not a gate.

## Testing policy

Read and follow `docs/agent-policy.md`. That file is the policy. This file does not restate it. It replaces the shorter testing rule that used to live in `agent.md`.

## Workflow

- Keep changes small and focused, and update `docs/prd.md` when behavior changes.
- Batch your fixes: finish all the changes, push once, and run CI once.

<!-- uncamp-rule:start v=2.0 -->
If your work starts something that keeps running or keeps holding CPU, memory, or disk after its command (for example a server or preview, even for a quick check), note it with uncamp MCP right after launch, decide and record with uncamp what should happen to it when the work is done, and follow the uncamp-session-end skill before your final answer, including for side steps. Never assume a keep.
<!-- uncamp-rule:end -->
