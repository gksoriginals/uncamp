# uncamp skills

Four portable Agent Skills share plain Markdown guidance and one set of safety rules. They guide the coding agent; the agent investigates and decides, and uncamp MCP stores the decisions and does the mechanics.

| Skill | What it does |
| --- | --- |
| `uncamp-session-end/` | When work starts something that keeps running or holding resources: note it, decide its end-of-task outcome from project memory or investigation, record the decision, follow it before replying, and update memory when the user corrects it. Never assume a keep. |
| `uncamp-hygienic-setup/` | Before setup, builds and installs: read project memory, research unfamiliar resources from principles, prefer cheaper repeatable setup, record reusable decisions. |
| `uncamp-memory-writer/` | How to read, write and revise reusable plain Markdown guidance, preserving user confirmations and conditions in prose. |
| `uncamp/` | Project setup, viewing memory, clearing project memory, removing uncamp from a project. |

## Install

```sh
npx uncamp install                      # or --host codex,claude,cursor
npx uncamp uninstall                    # keeps project records
npx uncamp install --dry-run
```

Install sets up the uncamp plugin (skills and MCP server) for Claude Code and Codex, the skills, MCP registration and rule for Cursor, and the one-line agent rule for every host (see [Install surfaces](engineering.md#install-surfaces)), copies the shared runtime to `~/.uncamp/runtime`, backs up host configs it edits, and moves only installer-owned replaced files to the Trash. There are no hooks or app lifecycle operations. Project setup happens inside the agent through the `uncamp` skill.

## Rules for skill text

- Describe principles, not resource-type lists. The agent works out what a resource is from the project.
- Code does mechanics only; see [the abstraction audit](abstraction-audit.md).
- Resolve linked worktrees to the primary project root. Leave unconfigured or opted-out projects alone. Only explicitly requested exact memory paths may be forgotten through checked Trash mechanics; other durable state remains protected.

Project memory format: [item-memory contract](item-memory.md). Outcome records: [cleanup records](cleanup-records.md).
