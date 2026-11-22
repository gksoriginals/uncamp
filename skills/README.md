# Trace skills

Three portable Agent Skills share schemas, memory rules, and safety helpers. They nudge the coding-agent harness to inspect project setup and resources, research what they do, decide with the user, use that harness's own tools for one-time or appropriate repeatable work, and keep Item / Actions current. There is no continuous monitor; the app reads local records, and the coding agent remains responsible for consent and action.

## Skills

| Skill | Purpose |
| --- | --- |
| `hygienic-setup/` | Inspect actual project setup and resource efficiency; research and improve with authorization, or record the evidence and proposed change. |
| `session-end-cleanup/` | Drain cues, stop workloads this session started unless a keep preference says otherwise, and Trash only with approval. |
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

The app maintains a separate database under `~/Library/Application Support/Trace/`. Skills do not write that database. Read [the shared item-memory contract](shared/item-memory.md) and each skill's `SKILL.md` before changing the memory format or lifecycle.

## Safety and project scope

Resolve linked worktrees to the primary project root. Stop when the project is not configured for skills. Skip suppressed items and never treat `.trace/` or Trace Application Support as disposable. Session-owned workloads stop by default in both modes after an identity recheck, subject to keep preferences. `record_only` forbids disk and tool-native removal. In `default`, filesystem Trash requires this-turn approval or exact path-and-fingerprint approval. Never permanently delete or empty macOS Trash. Record actual outcomes; a workload stop is not reclaimed storage.

See [plugins/README.md](../plugins/README.md) for host packaging, [docs/engineering.md](../docs/engineering.md) for data flows, and [docs/agent-policy.md](../docs/agent-policy.md) for repository change policy.
