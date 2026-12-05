# Discovery reconciliation validation

## What changed

Project discovery follows task activity, configuration and persistent relationships beyond the examples and saved records. Exact candidates are noted before further research; identity gaps remain explicit. Container examples include related images and cache entries, using build steps as attribution leads without assuming exclusive ownership. Shared/uncertain artifacts remain untouched and broad prune cannot bypass Trash requirements.

The public finish tool requires one compact agent-reported review per task: checked scope/evidence, candidate reconciliation and known gaps. Empty reviews persist, partial coverage remains visible in status/history, and closed bookkeeping never means exhaustive discovery. Standalone Trash bookkeeping explicitly reports discovery as unreported. No new tool, scanner, hook, dependency, resource-kind dispatch, task transcript or per-observation log is introduced.

## Verification

- `npm test`: 69 passed, including review persistence, empty reviews, history, task advancement, immutable retry, unresolved blocking and existing safety contracts.
- `python3 -m unittest discover -s tests/acceptance -v`: 30 passed through real stdio MCP. New checks reject missing review/unreconciled candidates, preserve empty partial coverage and keep standalone Trash discovery unreported.
- `npm run check:sync` and `git diff --check`: passed. Canonical rule and version changes were regenerated with `npm run sync`.
- `python3 evals/run.py --agent stub` and `--agent skill`: passed scripted/reference checks. These are not measurements of live model discovery.
- `python3 -m unittest discover -s evals/e2e/tests -v`: 31 passed.
- `npm pack --dry-run --json`: version 0.7.0, 35 shipped files, no tests shipped. Updated the historical-keep smoke fixture to supply the new review contract; did not run paid agent sessions.

Existing acceptance assertions remain. Finish fixtures now supply the user-approved required review argument so they still exercise lifecycle/safety failures rather than fail schema validation. One new retry test initially compared dynamic call diagnostics; it now compares the closure payload excluding diagnostics and asserts the saved task is byte-identical. A TypeScript inference issue from the coverage union was corrected with an explicit finish return type, without runtime changes.

## Limits

The deterministic tests verify the tool contract and state, not that a coding agent will discover every resource or report honestly. The agent still performs research and discovery. No live Claude/Codex/Cursor comparison or token-cost improvement is claimed. Each review adds a short scope statement and known gaps; existing task evidence is reused rather than copied into records. Docker images/cache were not inspected or removed on the user's machine during development.
