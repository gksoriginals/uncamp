# Trace skills

Four portable Agent Skills share schemas, memory rules, and safety helpers. They nudge the coding-agent harness to inspect project setup and resources, research their purpose and lifecycle, act when current user direction or complete project evidence establishes the exact action, use that harness's own tools for one-time or appropriate repeatable work, and keep Item / Actions current. Unresolved evidence means no action. There is no continuous monitor; the app reads local records, and the coding agent remains responsible for exact scope, protections and verification.

## Skills

| Skill | Purpose |
| --- | --- |
| `trace-hygienic-setup/` | Inspect actual project setup and resource efficiency; research and improve with authorization, or record the evidence and proposed change. |
| `trace-session-end/` | Drain cues, restore task and project-known baselines with evidence, stop eligible session workloads unless kept, and record outcomes. |
| `trace-memory-writer/` | Append and revise Item / Actions instructions, evidence, decision reasoning, and verified stop/removal outcomes. |
| `trace/` | Show the local Item / Actions table and discuss an item in the coding session. |

The skill packages live in `../skills/`. The canonical Python runtime is in `../cli/trace_runtime/`, project hook adapters are in `../plugins/trace/hooks/`, always-on project rules are in `../agent-rules/`, and installer/build scripts are in `../scripts/`. `../plugins/` contains generated host bundles; it is not a separate memory or cleanup engine.

## Install

```bash
./scripts/install-skills.sh --help
./scripts/install-skills.sh --host codex
./scripts/install-skills.sh --host cursor
./scripts/install-skills.sh --project ~/code/my-project
./scripts/install-skills.sh --opt-out --project ~/code/my-project
./scripts/install-skills.sh --uninstall --project ~/code/my-project
```

Check `--help` for supported hosts and current options. The app's project setup uses local wiring by default (hooks and `.trace` state); the installer also supports standard removable project guidance. Installation changes host/project files, so review its scope.

Project wiring installs SessionStart and Stop or SessionEnd adapters and an executable `.trace/bin/tracectl`. SessionStart captures the baseline and supplies the exact host ID and absolute CLI path. At end, a detached worker stops session-owned workloads unless the user chose to keep them, records the result and handles the matching cue. Codex requires hook trust in the host UI.

```bash
tracectl brief
tracectl formats
tracectl full-pass --project-root PATH
tracectl session-end --session-id ID --tokens .trace/tmp/usage.json
tracectl doctor
```

Use the command path and ID from hook context. Without that context, start with `brief`, take the ID it prints and expect a late-open warning if no host baseline exists. Use `.trace/tmp` for JSON and logs. `doctor` checks installed skills and the CLI against the install manifest and shows the exact reinstall command for stale copies.

## Local records

- `~/.trace/index.md` (legacy `index.json` can be read by the app).
- `<project>/.trace/memory/` — append-only event files.
- `<project>/.trace/decide-later.md` or legacy JSON — unresolved choices.
- `<project>/.trace/preferences.json` — project mode and suppressions.
- `<project>/.trace/hook-queue.jsonl` — project-local hook cues.

The app maintains a separate database under `~/Library/Application Support/Trace/`. Skills do not write that database. Read [the shared item-memory contract](../cli/trace_runtime/item-memory.md) and each skill's `SKILL.md` before changing the memory format or lifecycle.

## Safety and project scope

Resolve linked worktrees to the primary project root. Stop when the project is not configured for skills. Skip suppressed items and never treat durable `.trace/` state or Trace Application Support as disposable. In `default`, evidence-backed, project-scoped retirement may move eligible files to macOS Trash after exact identity/fingerprint, protected-path and never-touch checks; a scoped user instruction can also authorize an action. Durable `.trace/` state remains protected. Session-owned workloads stop by default in both modes after an identity recheck, subject to keep preferences. `record_only` forbids disk and tool-native retirement, but it does not disable eligible SessionEnd process stops. Never permanently delete or empty macOS Trash. Record decision evidence and actual outcomes; a workload stop is not reclaimed storage.

See [host packaging](../plugins/README.md), [engineering](engineering.md), and [repository change policy](agent-policy.md).
