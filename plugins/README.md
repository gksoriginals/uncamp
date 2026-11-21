# Trace install unit

One install wires skills, the project rule, hooks, and host plugins. There is no MCP server.

```bash
./skills/install.sh --project ~/code/my-project
./skills/install.sh --host cursor --project ~/code/my-project
./skills/install.sh --host all --project ~/code/my-project
./skills/install.sh --uninstall --project ~/code/my-project
./skills/install.sh --opt-out --project ~/code/my-project
```

`--host all` copies skills into the Cursor and Codex folders (what the app does) and registers plugins for Cursor, Codex, and Claude. `--host claude` copies skills into `~/.claude/skills`.

With `--project`, the installer also writes the rule into `AGENTS.md`, `.cursor/rules/trace.mdc`, and `CLAUDE.md`, and stop / session-end hooks that only append to `~/.trace/hook-queue.jsonl`.

## Host plugins

| Host | What install does |
| --- | --- |
| **Cursor** | Copies `plugins/cursor` → `~/.cursor/plugins/local/trace` (reload window if needed). |
| **Codex / Claude** | Syncs `plugins/marketplaces/trace` → `~/.trace-plugins/marketplace` (Stop/SessionEnd + `${CLAUDE_PLUGIN_ROOT}` only), then registers `trace@trace-local` via CLIs when present. |

Project hooks from `install_project.py` remain the reliable enqueue path; plugin bundles are the host-native packaging surface ([ADR-0051](../docs/adr/0051-shared-trash-policy-and-host-plugins.md)).

Full mode: session-end runs `shared/scripts/full_pass.py` to drain cues and list Item / Actions, then the agent enacts clear approvals. Trash policy is shared: app and skills both use `trash_check.py` / `move_to_trash` reason codes.
