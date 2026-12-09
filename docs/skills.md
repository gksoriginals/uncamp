# uncamp skills

Five portable Agent Skills share plain Markdown guidance and one set of safety rules. They guide the coding agent; the agent investigates, decides, and performs project-native actions. Uncamp MCP stores resource identities, decisions, and agent-reported verification, and provides memory and path-safety mechanics.

| Skill | What it does |
| --- | --- |
| `uncamp-session-end/` | When work starts something that keeps running or holding resources: note its identity and continue working. At task completion, reconcile task history and resources, use current task context and relevant memory, decide, act and verify, then link each decided resource to reusable handling guidance (any outcome) before closing. Never assume a keep. |
| `uncamp-hygienic-setup/` | Before setup, builds and installs: consult memory and investigate when it affects the task or safety; prefer cheaper repeatable setup. Defer routine cleanup research to task end. |
| `uncamp-memory-writer/` | One note per resource: the situation, researched recommendation, conditions and how to verify, for any outcome; user confirmations kept in their words; linked to the decided resources. |
| `resources/` | Show recorded resources as an inline Markdown table on request or command; no cleanup authorization. |
| `uncamp/` | Project setup, viewing memory, clearing project memory, removing uncamp from a project. |

## Install

```sh
npx uncamp install                      # or --host codex,claude,cursor
npx uncamp uninstall                    # keeps project records
npx uncamp install --dry-run
```

Install sets up the uncamp plugin (skills, MCP server and session-start context) for Claude Code and Codex, the local plugin session-start context plus skills, MCP registration and rule for Cursor, and the one-line agent rule for every host (see [Install surfaces](engineering.md#install-surfaces)), copies the shared runtime to `~/.uncamp/runtime`, backs up host configs it edits, and reports stale installer-owned files left in place. The rule and session-end skill ask the agent to infer when the user's objective is complete and run review once before its final answer. No Stop hook runs after each response. There is no app. Project setup happens inside the agent through the `uncamp` skill.

## Rules for skill text

- Describe principles, not resource-type lists. The agent works out what a resource is from the project.
- Code does mechanics only; see [the abstraction audit](abstraction-audit.md).
- Resolve linked worktrees to the primary project root. Leave unconfigured or opted-out projects alone. Only explicitly requested exact memory paths may be forgotten by the agent using a checked move to a recoverable Trash; other durable state remains protected.

Project memory format: [item-memory contract](item-memory.md). Outcome records: [cleanup records](cleanup-records.md).

Project review covers older leftovers as well as the current task. Explicit project analysis/cleanup requests route through `uncamp` and `uncamp-session-end`, including tasks that start nothing. `review_recorded_resources` separates `current_task` from `previous_sessions` and includes history by default; historical records are discovery hints, while native inventories cover unrecorded resources. Assessment scope, explicit keeps, active consumers and exact-path Trash approval still govern actions.

Reuse task context and applicable guidance already available; refresh missing/changed information rather than duplicating research. Unchanged explanatory follow-ups need no new sweep. Complete historical discovery follows every summary page, with focused detail reads where needed. Shared Markdown stays authoritative for resource guidance; native memories supplied by the harness are optional discovery hints. Editing instructions are in a separate reference loaded for edits.
