# macOS app acceptance checks

Run the current Swift app boundary checks on macOS:

```sh
python3 scripts/check-app.py
```

The fixture and fake CLI log are temporary and removed after a successful run.
Pass `--keep-fixture` to preserve them under `.trace/tmp/app-checks-*` for debugging.

The runner compiles the current app sources without `TraceApp.swift`, then runs
`TraceStoreChecks` against a fixture `tracectl`. It covers the CLI-backed project
and Item / Actions projection, duplicate roots and rows, project mode and category
mapping, the app's item-memory update request and refresh, visible status errors,
and the Activity summary contracts in `ActivityChecks.swift`. It does not touch
the user's Trace data or call a live model.

The fixture CLI includes a delayed response; the check verifies the main actor
continues to make progress while `tracectl` is running.

Compiled products are under `build/DerivedData/AppChecks/`.

The former `DiscoveryDismissChecks.swift` was a duplicate local settings type,
not a test of `AppModel`; dismissal and restore routing and CLI behavior are
covered by `cli/trace_runtime/tests/test_trace_cli.py`. The old Item Table,
Item Update, Project Mode and Refresh executables depended on the removed
`MarkdownStore`/`ProjectIndexFile` design. Their meaningful current contracts
are now exercised by `TraceStoreChecks`, the shared CLI tests, and the shared
item-memory tests. The old standalone `item-memory.json` fixture is no longer
needed because the current app receives status rows from `tracectl`.
