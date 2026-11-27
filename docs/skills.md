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

Project wiring installs SessionStart and Stop or SessionEnd adapters. SessionStart captures the baseline and supplies the exact host session ID. At end, a detached hook worker stops eligible session-owned workloads unless the user chose to keep them, records the result and handles the matching cue. Hooks call shared Trace runtime code directly; they run outside MCP. Codex requires hook trust in the host UI. Agent-invoked Trace data operations use the configured MCP server.

```bash
tracectl doctor
```

Use the session ID supplied in host context. MCP exposes project/session status and workload bookkeeping to the agent. `doctor` checks installed skills and host registration against the install manifest and shows the exact reinstall command for stale copies.

## Local records

- Trace stores its project index, append-only memory events, preferences and hook cues locally. The app and hooks use their documented storage interfaces; agents access project data through MCP instead of reading these paths directly.

The app maintains a separate database under `~/Library/Application Support/Trace/`. Skills do not write that database. Read [the shared item-memory contract](../cli/trace_runtime/item-memory.md) and each skill's `SKILL.md` before changing the memory format or lifecycle.

## Safety and project scope

Resolve linked worktrees to the primary project root. Stop when the project is not configured for skills. Skip suppressed items and never treat durable `.trace/` state or Trace Application Support as disposable. In `default`, research supports a recommendation; move eligible files to macOS Trash only after the user explicitly approves the exact action and exact identity/fingerprint, protected-path and never-touch checks pass. Durable `.trace/` state remains protected. Session-owned workloads stop by default in both modes after an identity recheck, subject to keep preferences. `record_only` forbids disk and tool-native retirement, but it does not disable eligible SessionEnd process stops. Never permanently delete or empty macOS Trash. Record decision evidence and actual outcomes; a workload stop is not reclaimed storage.

See [host packaging](../plugins/README.md), [engineering](engineering.md), and [repository change policy](agent-policy.md).
