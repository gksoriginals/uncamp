# Trace package sources and generated host bundles

`plugins/trace/trace-install.json` is the canonical install package definition. It describes Trace components, host capability profiles, and package manifests used by the installer and bundle generator. Canonical lifecycle hook code is in `plugins/trace/hooks/`; host-specific hook declarations and rule templates are in `plugins/trace/hosts/`. Skills remain under `skills/`, and the shared runtime remains under `cli/trace_runtime/`.

Generated host packages are written to `build/plugins/` and must not be edited by hand. Regenerate them with:

```sh
python3 scripts/sync_plugins.py --bundles-only
```

`python3 scripts/sync_plugins.py` also refreshes Trace-owned repository mirrors. CI checks generated parity with `--check`. `tracectl init` installs one shared runtime at `~/.trace/runtime` (package plus uv-built venv) that every host's MCP server and hooks run. Claude Code installs the marketplace bundle, copied to `~/.trace-plugins/marketplace`, as the plugin `trace@trace-local`: skills, hooks and the MCP server together, with `__TRACE_PYTHON__` and `__TRACE_RUNTIME__` filled in for the machine. Codex and Cursor take skills from their skills folders and MCP from their own config. Host skill packages omit the `tracectl` executable and legacy helper scripts. Coding agents use Trace MCP for project operations; project skills do not invoke `tracectl`. Host lifecycle hooks call shared runtime code directly. Trace.app bundles the installer payload and uses `tracectl` only as its local JSON interface. Marketplace output is a distribution catalog, not a second installer.
