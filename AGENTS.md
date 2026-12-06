# AGENTS.md

Notes for coding agents working on uncamp. Codex and Cursor read this file. The testing policy is not copied here.

## Product

uncamp helps coding agents clean up project resources no longer needed: workloads, stored artifacts and setup changes from current or earlier tasks, other agents and manual work, subject to current evidence and user instructions. It is only a harness plugin: skills, one agent rule, a small MCP server, and the harness's own UI. There are no hooks and no macOS app; the `uncamp` CLI only installs, uninstalls and runs the MCP server. uncamp is not a system monitor or a whole-Mac cleaner. The product source of truth is `docs/prd.md`; `docs/abstraction-audit.md` records what uncamp's code may still decide.

## Priorities

1. The skills come first: hygienic setup, session-end, and the memory writer. When the task creates a persistent resource, note its identity immediately and continue working. Before the final answer, review task resources and older project leftovers from previous sessions, other agents or manual work using current project evidence and the whole task context, consult relevant memory, investigate gaps, decide, act and verify. Routine decisions and cleanup may wait until task end; investigate earlier when the task or safety requires it. Task decisions stay in session state; reusable guidance belongs in plain Markdown. Retiring anything on disk requires explicit user approval for the exact path. Files go to Trash after protected-path and fingerprint checks.
2. `npx uncamp install` (or `node dist/cli.js install`) installs for the whole agent, with a per-project opt-out. The harness presents everything. uncamp's context cost is measured by the eval runner; there is no token cap.

## Safety rules (non-negotiable)

- Move items to the Trash. Never delete permanently. uncamp code never deletes. A native resource that cannot be sent to Trash (container volumes, images, build caches, remote objects) may be removed by the agent's native command only after the user approves the exact identities, recorded as `irreversible: true` with `user_approval` (user-approved 5 December 2026).
- Respect the never-delete list.
- Recheck the exact fingerprint immediately before an authorized retirement.
- Retire a resource only when current user instruction or current project research establishes the exact lifecycle action; unresolved evidence means no action. Never assume a keep: a resource stays after the task only when the user explicitly asked, or a memory entry the user confirmed says so.
- Keep defaults conservative.

## Firm rules

uncamp is early. Large changes are expected: treat everything outside these firm rules as a current guess you can replace freely, and update `docs/prd.md` when product behavior changes. Firm rules:

- The safety rules above.
- **Goal:** when a coding task ends or the user asks for project cleanup, project resources are reviewed and handled according to current evidence and user instructions, including older leftovers. Token cost is measured, never capped.
- **The harness judges, uncamp supports.** uncamp must work with any project resource. The coding agent uses project context, current evidence, project instructions and relevant documentation to identify a resource and choose the project's native lifecycle method, before the agent finishes. The agent performs the native action and records the verified outcome through MCP. uncamp code holds only mechanics: clean process stops with identity checks, safe Trash moves, memory reads and writes, and install plumbing. It does not decide what to keep or stop, does not dispatch by resource kind and does not execute commands read from memory. Do not add hardcoded lists of process names, ports, cache paths, kinds, or "what counts as a dev server" in code or mandatory skill probes. Project-conditional discovery examples in skills are allowed; explicitly ask the agent to investigate analogous resources and never treat examples as a complete taxonomy. Where uncamp already knows a fact (a noted workload's identity, a measured path), it fills it in rather than asking the agent to retype it. Record verified reusable procedures in resource-named Markdown notes, expressing scope, sources, conditions and evidence naturally where needed.
- **Install:** `uncamp install` (`src/setup.ts`), whole-agent with a per-project opt-out. The agent interface is skills, project instructions, and uncamp MCP. No hooks.
- **Storage:** local only; project guidance is editable resource-named Markdown under `.uncamp/memory/`, with content-hash revision snapshots. Minimal operational state lives in `.uncamp/sessions/`.
- Evals first; Cursor, Codex and Claude Code first; local dogfood until M2; macOS 14; harness-native presentation. A Cursor model pin is a preference, not a gate.

## Testing policy

Read and follow `docs/agent-policy.md`. That file is the policy. This file does not restate it. It replaces the shorter testing rule that used to live in `agent.md`.

## Layout

Canonical sources: `plugin/skills/`, `rules/project-rule.md`, `src/`. Plugin manifests, MCP config, the Cursor rule, `.claude-plugin/marketplace.json` and `.agents/plugins/marketplace.json` are generated by `npm run sync`; never edit those by hand. See `docs/engineering.md`.

## Workflow

- Keep changes small and focused, and update `docs/prd.md` when behavior changes.
- Batch your fixes: finish all the changes, push once, and run CI once.

<!-- uncamp-rule:start v=2.0 -->
When the user asks to install uncamp for a project or review/clean up project resources, check whether that project's `.uncamp/` directory exists. If absent, nudge the agent to run a first-use review: consult relevant native harness memories when available, research candidates from current project evidence, then show a table of candidates and proposed actions inline and wait for the user's choices before acting. A cleanup request by itself does not approve individual actions.

In an uncamp-configured project, immediately note exact identities of persistent resources you create, then continue work. At the completion of every task before your final answer, including tasks that start or create nothing, or on a project analysis/cleanup request, follow uncamp-session-end: review task resources and older project leftovers even when records are empty, using native project memories, project-driven discovery examples, current evidence and relevant guidance, act within scope, verify and remember reusable handling guidance for each resource (anything the project creates again, test fixtures included, is not a one-off). Reconcile candidates seen during task activity, follow related outputs beyond examples and report discovery gaps at closure. Reuse task context; explanatory follow-ups without changed evidence do not require another sweep. Use uncamp MCP tools for records and notes; never read or edit `.uncamp/` files directly. A keep needs the user's words asking to leave the resource after the task; a request to start, check or show it is not one. Honor explicit keeps; leave active/shared/uncertain resources untouched. Disk retirement requires exact-path approval, fresh fingerprint/protected-path checks and Trash. No whole-Mac sweep. Use occasional 🏕️ updates only for actual resource/memory operations, never developing or publishing uncamp.
<!-- uncamp-rule:end -->
