# Host plugins and hooks

The host bundles package enqueue hooks and host-specific metadata. Skills contain the project policy and memory workflow; plugin hooks do not inspect resources, write Item / Actions, ask for consent, or clean up.

## Installer and CLI

Use `./skills/install.sh --help` for current host/option support. Common forms:

```bash
./skills/install.sh --host cursor --project ~/code/project
./skills/install.sh --host codex --project ~/code/project
./skills/install.sh --host claude --project ~/code/project
tracectl doctor
```

The installer puts `tracectl` in `~/.local/bin` and shared helpers with the installed skills. The command is named `tracectl` to avoid collision with macOS `/usr/bin/trace`. If the command is unavailable, use the installed `trace-shared/scripts/full_pass.py` with `python3`.

`tracectl full-pass --project-root <project>` drains queued cues and reports coverage, risks, and Item / Actions. The harness must still walk the returned items and record its decisions. A hook enqueue is only a wake-up hint.

## Current host packaging

| Host | Source bundle | Hook packaging |
| --- | --- | --- |
| Cursor | `plugins/cursor/` | Cursor hook config and scripts. |
| Claude Code | `plugins/claude/` and `plugins/marketplaces/trace/` | Claude hooks/plugin marketplace bundle. |
| Codex | `plugins/codex/` and `plugins/marketplaces/trace/` | Codex hooks/plugin bundle. |
| Antigravity | `plugins/antigravity/` | Project rules and enqueue hooks. |

Do not infer support for another host from `AgentKind` or a UI badge. Check the installer, bundle, and adapter code. The native app's agent sessions currently use Cursor ACP and Codex app-server adapters; project skill wiring is a separate capability.

## Project wiring and mode

The app's discovered-project flow uses local wiring: hooks plus `.trace` state. The shell installer can also manage removable project rules. Unconfiguration removes Trace wiring and tracking while leaving the project's memory files in place. The two project modes are `default` and `record_only`; there is no Discovery/Full pair. `record_only` records only. `default` allows an approved action to be carried out by the coding harness after the required checks.

There is no MCP server. No app path performs Trash or proposal execution. The coding harness owns the user interaction and enactment. See [the skill instructions](../skills/README.md) and [ADR index](../docs/adr/README.md).
