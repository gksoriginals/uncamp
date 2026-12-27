# AGENTS.md

Notes for coding agents working on uncamp. Codex and Cursor read this file. The testing policy is not copied here.

## Product

uncamp helps coding agents clean up project resources no longer needed: workloads, stored artifacts and setup changes from current or earlier tasks, other agents and manual work, subject to current evidence and user instructions. It is a harness plugin: skills, one agent rule, session-start context, a small MCP server, and the harness's own UI. Session-start context can provide conversation identity; the agent judges when the user's objective is complete. There is no per-response Stop hook. There is no macOS app; the `uncamp` CLI installs, uninstalls and runs the MCP server. uncamp is not a system monitor or a whole-machine cleaner. The product source of truth is `docs/prd.md`; `docs/abstraction-audit.md` records what uncamp's code may still decide.

## Priorities

1. The skills come first: hygienic setup, session-end, and the memory writer. When the task creates a persistent resource, note its identity immediately and continue working. Before the final answer, review task resources and older project leftovers from previous sessions, other agents or manual work using current project evidence and the whole task context, consult relevant memory, investigate gaps, decide, act and verify. Routine decisions and cleanup may wait until task end; investigate earlier when the task or safety requires it. Task decisions stay in session state; reusable guidance belongs in plain Markdown. Retiring anything on disk requires explicit user approval for the exact path. The agent uses its own native move to a recoverable Trash after protected-path and fingerprint checks.
2. `npx uncamp install` (or `node dist/cli.js install`) installs for the whole agent, with a per-project opt-out. The harness presents everything. uncamp's context cost is measured by the eval runner; there is no token cap.

## Safety rules (non-negotiable)

- Use the agent's own native move to a recoverable Trash. If no recoverable Trash exists or the move fails, leave the file in place, report it and ask; never fall back to permanent deletion (rm -rf). uncamp code never moves files to Trash. A native resource that cannot be sent to Trash (container volumes, images, build caches, remote objects) may be removed by the agent's native command only after the user approves the exact identities, recorded as `irreversible: true`, `approved_identity` and a concise `user_approval` marker (user-approved 5 December 2026).
- Respect the never-delete list.
- Recheck the exact fingerprint immediately before an authorized retirement.
- Retire a resource only when current user instruction or current project research establishes the exact lifecycle action; unresolved evidence means no action. Assess active resources for current users and dependencies; liveness alone is neither a keep nor a reason to retire. Never assume a keep: a resource stays after the task only when the user explicitly asked, or a memory entry the user confirmed says so.
- Keep defaults conservative.

## Firm rules

uncamp is early. Large changes are expected: treat everything outside these firm rules as a current guess you can replace freely, and update `docs/prd.md` when product behavior changes. Firm rules:

- The safety rules above.
- **Goal:** when a coding task ends or the user asks for project cleanup, project resources are reviewed and handled according to current evidence and user instructions, including older leftovers. Token cost is measured, never capped.
- **The harness judges, uncamp supports.** uncamp must work with any project resource, including persistent resources evidenced by project configuration or documentation that are currently stopped or disconnected. The coding agent uses project context, current evidence, project instructions and relevant documentation to identify each resource and choose its native lifecycle method, before the agent finishes. The agent performs the native action and records the chosen action and verified outcome through MCP. Assess active resources for current users and dependencies; liveness alone does not decide whether to act. uncamp does not dispatch by resource kind or execute commands from memory. Do not add hardcoded lists of process names, ports, cache paths, kinds, or "what counts as a dev server" in code or mandatory skill probes. Project-conditional discovery examples in skills are allowed; explicitly ask the agent to investigate analogous resources and never treat examples as a complete taxonomy. Where uncamp already knows a fact (a noted resource's identity or a measured path), it fills it in rather than asking the agent to retype it. Record verified reusable procedures in resource-named Markdown notes, expressing scope, sources, conditions and evidence naturally where needed.
- **Install:** `uncamp install` (`src/setup.ts`), whole-agent with a per-project opt-out. The agent interface is skills, project instructions, session-start context, and uncamp MCP. The agent uses conversation context to judge objective completion; it retains resource judgment and actions.
- **Storage:** local only; project guidance is editable resource-named Markdown under `.uncamp/memory/`, with content-hash revision snapshots. Minimal operational state lives in `.uncamp/sessions/`.
- Evals first; Cursor, Codex and Claude Code first; local dogfood until M2; harness-native presentation. Agent-led project lifecycle work is platform-native; installer-owned paths are reported and left in place. A Cursor model pin is a preference, not a gate.

## Testing policy

Read and follow `docs/agent-policy.md`. That file is the policy. This file does not restate it. It replaces the shorter testing rule that used to live in `agent.md`.

## Layout

Canonical sources: `plugin/skills/`, `rules/project-rule.md`, `src/`. Plugin manifests, MCP config, the Cursor rule, `.claude-plugin/marketplace.json` and `.agents/plugins/marketplace.json` are generated by `npm run sync`; never edit those by hand. See `docs/engineering.md`.

## Workflow

- Keep changes small and focused, and update `docs/prd.md` when behavior changes.
- Batch your fixes: finish all the changes, push once, and run CI once.

<!-- uncamp-rule:start v=2.0 -->
Uncamp helps you handle what project work leaves running, stored or changed. Ask what still needs care. Use task history to find those effects. Routine work history alone needs no resource record.

Use your judgment to identify when the user's objective is complete. Progress or steering is not by itself task completion. In configured projects run uncamp-session-end once before the final answer, even if you created nothing. Also use it for project installation, or for analysis or cleanup of leftover project runtime resources (servers, processes, containers, worktrees, build artifacts, previews). Cleaning up source code, refactoring or removing dead code is not an uncamp request. Reuse a completed review for unchanged follow-ups. Check current and older project resources whether active or dormant. Follow related outputs beyond examples. Report gaps or interrupted reviews as pending.

For project installation or review/cleanup, check for .uncamp/ first. If absent, or MCP setup reports first_use, research and recommend actions with evidence in an inline table and wait for the user's response. Published guidance alone does not configure a clone. Later cleanup requests authorize clear reversible project actions. Check identity, consumers and dependencies. Leave shared or uncertain resources untouched. Keeps require explicit user instructions.

Use MCP for records and guidance, never direct .uncamp/ reads. Verify native outcomes. Disk retirement requires exact-path approval, protection and git checks, a measured fingerprint rechecked immediately before your native move to recoverable Trash. If unavailable or unsuccessful, leave in place, report and ask. Never permanently delete. Irreversible native actions require exact-identity approval. Reserve 🏕️ for substantive resource or memory work.

Local records stay private. If a resource note would help contributors on other machines, use the memory-writer's sharing procedure: show an exact sanitized copy and ask before publishing it. Never publish session records or local preferences.
<!-- uncamp-rule:end -->
