# Host plugins and hooks

The host bundles package lifecycle hooks and host-specific metadata. Hooks capture the baseline and close the session. Skills guide resource discovery, Item / Actions and consent for disk cleanup.

## Installer and CLI

Use `tracectl init --help` for the canonical installer interface. `scripts/install-skills.sh`
is a compatibility wrapper around the same Python CLI implementation. Common forms:

```bash
./scripts/install-skills.sh --host cursor --project ~/code/project
./scripts/install-skills.sh --host codex --project ~/code/project
./scripts/install-skills.sh --host claude --project ~/code/project
tracectl doctor --json
tracectl status --json
```

The installer puts `tracectl` in `~/.local/bin` and shared helpers with the installed skills. The command is named `tracectl` to avoid collision with macOS `/usr/bin/trace`. `init --host auto` detects known coding agents from PATH, app bundles, and config directories, then skips hosts with a Trace opt-out marker. Contract names and schemas are documented in [the CLI contract](../docs/cli-contract.md).

`tracectl full-pass --project-root <project>` drains queued cues and reports coverage, risks, and Item / Actions. The harness must still walk the returned items and record its decisions. Setup cues are wake-up hints. End cues are handled once the session receipt is recorded.

## Current host packaging

Edit the hook scripts in `integrations/hooks/` and the four host configs in `plugins/hooks-src/`. Plugin versions come from `runtime/shared/VERSION`. Run `python3 scripts/sync_plugins.py` to regenerate the checked-in bundles and Trace-owned repository mirrors. CI runs the same command with `--check` to detect drift. In a checkout with read-only mirrors, use `--bundles-only` and `--out-patch <file>`, then apply the patch in a writable checkout.

| Host | Generated bundle | Hook packaging |
| --- | --- | --- |
| Cursor | `plugins/cursor/` | Cursor hook config and scripts. |
| Claude Code | `plugins/claude/` and `plugins/marketplaces/trace/` | Claude hooks/plugin marketplace bundle. |
| Codex | `plugins/codex/` and `plugins/marketplaces/trace/` | Codex hooks/plugin bundle. |
| Antigravity | `plugins/antigravity/` | Project rules and Stop adapter. |

Do not infer support for another host from `AgentKind` or a UI badge. Check the installer, bundle, and adapter code. The native app's agent sessions currently use Cursor ACP and Codex app-server adapters; project skill wiring is a separate capability.

## Project wiring and mode

The app's discovered-project flow uses local wiring: hooks plus `.trace` state. The shell installer can also manage removable project rules. Unconfiguration removes Trace wiring and tracking while leaving the project's memory files in place. The two project modes are `default` and `record_only`; there is no Discovery/Full pair. `record_only` records only. `default` allows an approved action to be carried out by the coding harness after the required checks.

There is no MCP server. No app path performs Trash or proposal execution. The coding harness owns the user interaction and enactment. See [the skill instructions](../skills/README.md) and [ADR index](../docs/adr/README.md).

## Cursor host token usage (D4)

Headless cursor-agent reports token usage in its stream-json output (a `result` event with a `usage` field), not in the hook transcript. Two supported paths:

1. **SessionEnd payload**: if the runner includes usage fields directly in the `sessionEnd` hook payload (`input_tokens`, `output_tokens`, `total_tokens`, or nested under `usage`), the hook adapter reads them automatically.
2. **Post-session runner call**: after the session ends, the runner may call:
   ```bash
   tracectl session-usage --session <id> --from-stream <stream.jsonl>
   ```
   to parse the stream-json file and attach usage to the session. Use `--tokens <file.json>` instead to supply `{"input": N, "output": N, "total": N}` directly.

`tracectl session-status --session <id>` prints one compact line showing host tokens vs Trace estimate — use it to verify attribution. Trace tokens are tracked on every session for every host via per-session CLI self-metering (`<id>.usage.jsonl` sidecar).
