# uncamp port spec (Python Trace runtime -> TypeScript)

> Status: done. The Python runtime this spec ported from was removed after the port; see commit 66def0e for `cli/trace_runtime/`.

The Python runtime in `cli/trace_runtime/` is the behaviour reference. Port it to TypeScript under `src/`
with the rename below. Behaviour, receipts and error texts stay the same unless this spec says otherwise.

## Acceptance contract (do not edit these to make them pass)
- `tests/acceptance/test_mcp_server.py` — black-box stdio MCP checks against `node dist/cli.js mcp`.
- `tests/acceptance/test_cli.py` — install/uninstall for codex, claude, cursor in a throwaway HOME; `project register`.
- Run: `npm run build && ~/.trace/runtime/venv/bin/python -m unittest discover -s tests/acceptance`
  (that interpreter has the Python `mcp` client; system python3 skips the MCP tests). All must pass, none skipped
  except on purpose. If a test has a real bug, do not weaken it: write the reason in the notes file.

## Stack
Node 22, ESM, `strict` TypeScript (`tsc` 7, already installed). Runtime deps only `@modelcontextprotocol/sdk`
and `zod` (installed). No other dependencies. `npm run build` -> `dist/`. Unit tests: `node:test` +
`node:assert` files at `src/test/*.test.ts` -> `dist/test/*.test.js`, run by `npm test`.

## Rename
| Trace | uncamp |
|---|---|
| `trace_<tool>` (16 tools) | `uncamp_<tool>` |
| project `.trace/` | `.uncamp/` |
| `~/.trace`, `TRACE_HOME` | `~/.uncamp`, `UNCAMP_HOME` |
| `TRACE_TRASH_ROOT`, any `TRACE_*` env | `UNCAMP_TRASH_ROOT`, `UNCAMP_*` |
| MCP server name/key `trace` / `Trace` | `uncamp` |
| marketplace `trace-local`, plugin `trace@trace-local`, `~/.trace-plugins/marketplace` | `uncamp-local`, `uncamp@uncamp-local`, `~/.uncamp-plugins/marketplace` |
| rule markers `trace-rule:start/end`, `.cursor/rules/trace.mdc`, `.claude/rules/trace.md` | `uncamp-rule:start/end`, `uncamp.mdc`, `uncamp.md` |
| skills `trace`, `trace-*` | `uncamp`, `uncamp-*` (already renamed in `skills/`) |
| eval trash `trace-out/trash` | `uncamp-out/trash` |
Product name in user-facing text is lowercase `uncamp`.

## Layout
- `src/cli.ts` — `#!/usr/bin/env node`. Commands: `--version`, `--help`, `mcp` (stdio server),
  `install [--host codex,claude,cursor] [--dry-run]`, `uninstall [--host ...] [--dry-run]`,
  `project register <path>` (index only, like `upsert_project`), `project setup <path> --host <h> [--mode local]`
  (like `configure_project`), `project remove <path>`. JSON output for install/uninstall
  (`{"status": "installed"|"uninstalled"|"dry-run", "actions": [...]}`). Unknown host -> exit 2, no writes.
  Default hosts: the ones of the three that are detected (binary on PATH or config dir exists).
- `src/mcp/server.ts` — `McpServer` named `uncamp`, version from package.json, same server instructions and
  tool docstrings as `mcp_server.py` (renamed). Every tool returns `structuredContent` with the same fields as
  the Python receipts, and `isError: true` with the Python error text on refusal.
- `src/core.ts` (atomic writes, locks via lock files, frontmatter, redaction, validation), `src/memory.ts`,
  `src/guidance.ts`, `src/session.ts`, `src/workloads.ts`, `src/preferences.ts`, `src/projectRoot.ts`,
  `src/approvals.ts`, `src/trash.ts`, `src/setup.ts`, `src/install/*.ts`, `src/memoryTools.ts`,
  `src/scripts/sync.ts`. Port module by module; keep names close to Python for review.
- Markdown memory format stays byte-compatible with Python (`<event_id>.md`, same frontmatter keys, same body),
  so copied Trace memory reads unchanged. Keep the index format (`index.md` frontmatter + json block).

## Platform pieces
- Process inspection: `ps` (`-o pid=,ppid=,lstart=,command=`) and `lsof -nP -iTCP -sTCP:LISTEN -a -p <pid>`;
  listening ports include child processes. No native addons. Identity = pid + start time + command hash, as in Python.
- Trash: macOS runs `swift - <path>` with the same Swift script on stdin (`FileManager.trashItem`), stdout = destination
  (tests put a fake `swift` on PATH). Linux/CI: `UNCAMP_TRASH_ROOT` folder. Never `rm`/`unlink` user files; the only
  deletion path is Trash.

## Memory tools (new)
All take `project_path`; the project must be configured (same check as guidance tools).
- `uncamp_list_memory` -> `{count, entries:[{id, name, kind, location, event_id, file, summary, decision, user_confirmed}]}`
  one row per current entry (`current_items`); `file` = absolute path of the current note; `summary` = first
  recommendation text; `decision`/`user_confirmed` as `saved_memory` computes them (entry word, else sidecar).
- `uncamp_view_memory(item_id)` -> `{id, event_id, file, markdown, history, recommendations}`; `markdown` = raw file
  text; `history` = event ids of this entry oldest->newest (revision chain). Unknown id -> error.
- `uncamp_edit_memory(item_id, base_event_id, recommendations, reason, sources)` -> new revision (correction_of base,
  same `what`), `{status:"edited", event_id, revision_of, item_id}`. Refuse unless some source starts with `user:`
  (error text mentions `user:`). Stale base -> same "changed since it was read" refusal. History is kept.
- `uncamp_delete_memory(item_id, reason, sources)` -> moves every note of the entry (current and history) to the
  Trash and drops the entry from `resource-identities.json`, `{status:"moved_to_trash", item_id, files, trash_destinations}`.
  Refuse unless a `user:` source. After delete, `saved_memory` no longer returns it.

## Install (Claude Code, Codex, Cursor only)
Port `setup.py` install/uninstall/configure_project for these three hosts. Drop legacy hooks cleanup, Trace.app
handling, uv/venv, app tiers and every other host (Gemini/Antigravity etc. are later work).
- Copy the package (`dist/`, `package.json`, production `node_modules/`, `skills/`, `agent-rules/`, `plugins/`) to
  `~/.uncamp/runtime/`. MCP entry everywhere: `command` = absolute `process.execPath`, `args` =
  [`~/.uncamp/runtime/dist/cli.js`, `mcp`] (absolute paths).
- Generate host bundles (port `scripts/sync_plugins.py` + `sync_rules.py` into `src/scripts/sync.ts`; the generated
  root moves under `~/.uncamp/runtime/plugins-build` at install time; `--check` mode verifies committed rule outputs).
- Codex: text-edit `~/.codex/config.toml` (no TOML dependency; keep all other content): `[mcp_servers.uncamp]`,
  `[marketplaces.uncamp-local]` (`source_type = "local"`, `source` = marketplace dir), `[plugins."uncamp@uncamp-local"]`
  `enabled = true`. Skills -> `~/.agents/skills`. Rule block in `~/.codex/AGENTS.md`.
- Claude: marketplace at `~/.uncamp-plugins/marketplace` (with `.claude-plugin/marketplace.json`, `.codex-plugin/plugin.json`,
  `.mcp.json` rendered with the node + cli paths), then `claude plugin marketplace add <dir> --scope user` and
  `claude plugin install uncamp@uncamp-local --scope user` using `UNCAMP_CLAUDE_CLI` or `claude` on PATH.
  Skills -> `~/.claude/skills`.
- Cursor: bundle at `~/.cursor/plugins/local/uncamp` (`.cursor-plugin/plugin.json`), `~/.cursor/mcp.json`
  `mcpServers.uncamp`. Skills -> `~/.cursor/skills`.
- Before editing any existing host config file, write `<file>.uncamp-backup-<timestamp>` next to it.
- `~/.uncamp/install-manifest.json` records what was created; uninstall removes only that (Trash for files/dirs
  uncamp created, text-edits for shared configs) and leaves user entries byte-identical. Install is idempotent.

## Unit tests to port (TS, `src/test/`)
Port the intent of `cli/trace_runtime/tests/test_*.py` except `test_mcp_server` (acceptance), `test_legacy_hooks`,
`test_sync_plugins`, and host cases for hosts other than codex/claude/cursor. Include memory tool unit tests.

## Do not
Commit, push, publish to npm, or touch anything outside this repo (except reading `~/.trace/runtime/venv/bin/python`
to run tests). Do not delete `cli/trace_runtime/` (it is removed later). No new dependencies.
