# Trace package sources and generated host bundles

`plugins/trace/trace-install.json` is the canonical install package definition. It describes the Trace components, host capability profiles, and package manifests used by `tracectl` and the bundle generator. Canonical lifecycle hook code is in `plugins/trace/hooks/`; host-specific hook declarations and rule templates are in `plugins/trace/hosts/`. Skills remain under `skills/`, and the private CLI implementation remains under `cli/trace_runtime/`.

Generated host packages are written to `build/plugins/` and must not be edited by hand. Regenerate them with:

```sh
python3 scripts/sync_plugins.py --bundles-only
```

`python3 scripts/sync_plugins.py` also refreshes Trace-owned repository mirrors. CI checks generated parity with `--check`. `tracectl` is the only install/configure/verify/repair/uninstall path; the app delegates onboarding to that CLI. Marketplace output is a distribution catalog, not a second installer.
