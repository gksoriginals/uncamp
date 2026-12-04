# Trace skills

Four portable Agent Skills share one memory schema and one set of safety rules. They guide the coding agent; the agent investigates and decides, and Trace MCP stores the decisions and does the mechanics.

| Skill | What it does |
| --- | --- |
| `trace-session-end/` | When work starts something that keeps running or holding resources: note it, decide its end-of-task outcome from project memory or investigation, record the decision, follow it before replying, and update memory when the user corrects it. Never assume a keep. |
| `trace-hygienic-setup/` | Before setup, builds and installs: read project memory, research unfamiliar resources from principles, prefer cheaper repeatable setup, record reusable decisions. |
| `trace-memory-writer/` | How to read, write and revise project memory items and verified outcomes; user-confirmed decisions carry the user's words as a `user:` source. |
| `trace/` | Project setup, viewing memory, clearing project memory, removing Trace from a project. |

## Install

```sh
python3 scripts/setup.py install --host auto          # or --host codex,claude,cursor
python3 scripts/setup.py uninstall --host all          # keeps project records
python3 scripts/setup.py install --host all --dry-run --json
```

Install writes skills, the one-line agent rule and the MCP registration for each selected host, builds the shared runtime at `~/.trace/runtime`, strips any legacy Trace hook registrations (with a backup), and moves old Trace leftovers to the Trash. An old Trace app bundle is reported, never touched. Project setup happens inside the agent through the `trace` skill.

## Rules for skill text

- Describe principles, not resource-type lists. The agent works out what a resource is from the project.
- Code does mechanics only; see [the abstraction audit](abstraction-audit.md).
- Resolve linked worktrees to the primary project root. Leave unconfigured or opted-out projects alone. Never treat `.trace/` state as a cleanup target.

Project memory format: [item-memory contract](../cli/trace_runtime/item-memory.md). Outcome records: [cleanup records](../cli/trace_runtime/cleanup-records.md).
