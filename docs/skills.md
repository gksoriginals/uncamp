# uncamp skills

Four portable Agent Skills share one memory schema and one set of safety rules. They guide the coding agent; the agent investigates and decides, and uncamp MCP stores the decisions and does the mechanics.

| Skill | What it does |
| --- | --- |
| `uncamp-session-end/` | When work starts something that keeps running or holding resources: note it, decide its end-of-task outcome from project memory or investigation, record the decision, follow it before replying, and update memory when the user corrects it. Never assume a keep. |
| `uncamp-hygienic-setup/` | Before setup, builds and installs: read project memory, research unfamiliar resources from principles, prefer cheaper repeatable setup, record reusable decisions. |
| `uncamp-memory-writer/` | How to read, write and revise project memory items and verified outcomes; user-confirmed decisions carry the user's words as a `user:` source. |
| `uncamp/` | Project setup, viewing memory, clearing project memory, removing uncamp from a project. |

## Install

```sh
npx uncamp install                      # or --host codex,claude,cursor
npx uncamp uninstall                    # keeps project records
npx uncamp install --dry-run
```

Install sets up the uncamp plugin (skills and MCP server) for Claude Code and Codex, the skills, MCP registration and rule for Cursor, and the one-line agent rule for every host (see [Install surfaces](engineering.md#install-surfaces)), builds the shared runtime at `~/.uncamp/runtime`, strips any legacy uncamp hook registrations (with a backup), and moves old uncamp leftovers to the Trash. An old uncamp app bundle is reported, never touched. Project setup happens inside the agent through the `uncamp` skill.

## Rules for skill text

- Describe principles, not resource-type lists. The agent works out what a resource is from the project.
- Code does mechanics only; see [the abstraction audit](abstraction-audit.md).
- Resolve linked worktrees to the primary project root. Leave unconfigured or opted-out projects alone. Never treat `.uncamp/` state as a cleanup target.

Project memory format: [item-memory contract](item-memory.md). Outcome records: [cleanup records](cleanup-records.md).
