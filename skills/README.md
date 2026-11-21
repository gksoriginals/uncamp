# Trace skills

Three portable Agent Skills share schemas, memory rules, and safety helpers. They nudge the coding-agent harness to inspect project setup and resources, research what they do, decide with the user, use that harness's own tools for one-time or appropriate repeatable work, and keep Item / Actions current. There is no continuous monitor; the app reads local records, and the coding agent remains responsible for consent and action.

## Skills

| Skill | Purpose |
| --- | --- |
| `hygienic-setup/` | Inspect actual project setup and resource efficiency; research and improve with authorization, or record the evidence and proposed change. |
| `session-end-cleanup/` | Drain cues when required, walk Item / Actions, ask about eligible session-owned workloads, and enact only authorized decisions in `default` mode. |
| `memory-writer/` | Append and revise Item / Actions instructions, evidence, decision reasoning, and verified stop/removal outcomes. |
| `trace/` | Show the local Item / Actions table and discuss an item in the coding session. |

`shared/` contains the shared contract and helper scripts. `plugins/` packages host hooks; it is not a separate memory or cleanup engine.

## Install

```bash
./skills/install.sh --help
./skills/install.sh --host codex
./skills/install.sh --host cursor
./skills/install.sh --project ~/code/my-project
./skills/install.sh --opt-out --project ~/code/my-project
./skills/install.sh --uninstall --project ~/code/my-project
```

Check `--help` for supported hosts and current options. The app's project setup uses local wiring by default (hooks and `.trace` state); the installer also supports standard removable project guidance. Installation changes host/project files, so review its scope.

Hooks only enqueue cues. `tracectl full-pass --project-root <path>` drains cues and reports current Item / Actions and inventory facts; running it is not a substitute for the agent's follow-up walk and memory updates. `tracectl doctor` reports CLI/helper availability.

## Local records

- `~/.trace/index.md` (legacy `index.json` can be read by the app).
- `<project>/.trace/memory/` — append-only event files.
- `<project>/.trace/decide-later.md` or legacy JSON — unresolved choices.
- `<project>/.trace/preferences.json` — project mode and suppressions.
- `<project>/.trace/hook-queue.jsonl` — project-local hook cues.

The app maintains a separate database under `~/Library/Application Support/Trace/`. Skills do not write that database. Read [the shared item-memory contract](shared/item-memory.md) and each skill's `SKILL.md` before changing the memory format or lifecycle.

## Safety and project scope

Resolve linked worktrees to the primary project root. Stop when the project is not configured for skills. Skip suppressed items and never treat `.trace/` or Trace Application Support as disposable. `record_only` never stops or removes resources. In `default`, stopping or retiring a workload requires current user authorization and an action-time identity/use recheck; filesystem Trash additionally requires this-turn approval or exact path-and-fingerprint approval. Never permanently delete or empty macOS Trash. Record actual outcomes; a workload stop is not reclaimed storage.

See [plugins/README.md](../plugins/README.md) for host packaging, [docs/engineering.md](../docs/engineering.md) for data flows, and [docs/agent-policy.md](../docs/agent-policy.md) for repository change policy.
