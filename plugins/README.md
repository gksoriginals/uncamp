# Trace install unit

One install wires skills, the project rule, hooks, host plugins, and a thin `tracectl` CLI on PATH. There is no MCP server. Skills own find/decide/enact; helpers are safety, facts, and packaging only ([ADR-0054](../docs/adr/0054-what-why-harness-chooses-how.md), [ADR-0060](../docs/adr/0060-trace-cli-path-helper.md)).

```bash
./skills/install.sh --project ~/code/my-project
./skills/install.sh --host cursor --project ~/code/my-project
./skills/install.sh --host claude --project ~/code/my-project
./skills/install.sh --host all --project ~/code/my-project
./skills/install.sh --uninstall --project ~/code/my-project
./skills/install.sh --opt-out --project ~/code/my-project
tracectl doctor   # after install: python3, CLI PATH, helpers, allow-rule tip
```

`--host all` copies skills into the Cursor and Codex folders (what the app does) and registers plugins for Cursor, Codex, and Claude. `--host claude` copies skills into `~/.claude/skills`.

With `--project`, the installer also writes the rule into `AGENTS.md`, `.cursor/rules/trace.mdc`, and `CLAUDE.md`, and stop / session-end / SessionStart hooks (enqueue + wake). It installs `~/.local/bin/tracectl` (add that directory to PATH if needed). The name is **`tracectl`**, not `trace`, because macOS ships `/usr/bin/trace`.

## Harness allow-rules (permissions)

SessionStart wake asks the agent to run a helper. Headless and interactive hosts allowlist command shapes:

| Prefer | Avoid |
| --- | --- |
| `tracectl` (covers `tracectl full-pass …`) | macOS `/usr/bin/trace` |
| or `python3` + `…/trace-shared/scripts/full_pass.py` | Absolute Homebrew `…/python3.15` |
| | Bare `full_pass.py` with no path |

One allow-rule per machine is enough. `tracectl doctor` prints the tip. Running the helper is **not** finished Trace work — walk Item / Actions and record via skills.

## Host plugins

| Host | What install does |
| --- | --- |
| **Cursor** | Copies `plugins/cursor` → `~/.cursor/plugins/local/trace` (reload window if needed). |
| **Codex / Claude** | Syncs `plugins/marketplaces/trace` → `~/.trace-plugins/marketplace` (Stop/SessionEnd/SessionStart + `${CLAUDE_PLUGIN_ROOT}` only), then registers `trace@trace-local` via CLIs when present. |

Project hooks from `install_project.py` remain the reliable enqueue path; plugin bundles are the host-native packaging surface ([ADR-0051](../docs/adr/0051-shared-trash-policy-and-host-plugins.md)).

Default mode: session-end runs `tracectl full-pass` (or `python3 …/full_pass.py`) to drain cues and list Item / Actions / `inventory_work`, then the agent records and enacts clear approvals. Trash policy is shared: app and skills both use `trash_check.py` / `move_to_trash` reason codes.
