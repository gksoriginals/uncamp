# uncamp package sources and generated host bundles

`plugins/uncamp/uncamp-install.json` describes uncamp's components and the v1 hosts (Claude Code, Codex, Cursor);
`later_hosts` lists hosts that are planned but not shipped (Gemini CLI, Antigravity and others). Rule templates are in
`plugins/uncamp/hosts/`. Skills live under `skills/` and the runtime under `src/`.

Host bundles are generated, never edited by hand. `uncamp install` writes them to `~/.uncamp/runtime/plugins-build/`;
`node dist/scripts/sync.js` regenerates them and `--check` (run in CI) verifies the committed rule outputs.

Every host's MCP entry runs the installed runtime: `node ~/.uncamp/runtime/dist/cli.js mcp`. Claude Code installs the
marketplace bundle, copied to `~/.uncamp-plugins/marketplace`, as the plugin `uncamp@uncamp-local` (skills plus MCP
server). Codex gets `[mcp_servers.uncamp]`, the `uncamp-local` marketplace and the `uncamp@uncamp-local` plugin in
`~/.codex/config.toml`; Cursor gets `mcpServers.uncamp` in `~/.cursor/mcp.json` and the local plugin under
`~/.cursor/plugins/local/uncamp`.
