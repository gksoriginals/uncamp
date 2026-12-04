# Trace package sources and generated host bundles

`plugins/trace/trace-install.json` is the canonical install package definition: Trace components, host capability profiles, and the package manifests used by the installer and bundle generator. Rule templates are in `plugins/trace/hosts/`. Skills live under `skills/` and the shared runtime under `cli/trace_runtime/`.

Generated host packages are written to `build/plugins/` (gitignored) and must not be edited by hand. Regenerate them with:

```sh
python3 scripts/sync_plugins.py
```

CI checks generated parity with `--check`. `python3 scripts/setup.py install` builds one shared runtime at `~/.trace/runtime` (package plus a uv-built venv) that every host's MCP server runs. Claude Code installs the marketplace bundle, copied to `~/.trace-plugins/marketplace`, as the plugin `trace@trace-local` (skills plus MCP server). Codex and Cursor get the MCP entry in their native config; Codex's `trace@trace-local` plugin is refreshed when it is registered, and Cursor gets the local plugin (skills and rules) under `~/.cursor/plugins/local/trace`. There are no hooks. The repository no longer tracks generated `.agents/` mirrors; hosts use the installed plugin.
