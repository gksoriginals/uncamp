# Coverage matrix

Every behaviour uncamp requires, and what checks it. **Unit** = `npm test` (`src/test/`). **Acceptance** = black-box stdio MCP and install tests (`npm run test:acceptance`). **Live** = fresh agent sessions on this local build, scored from machine state and task state (`python3 evals/e2e/loop_eval.py`, plus `smoke.py` and `project_cleanup_smoke.py`). Mechanics passing never stands in for a live loop result. Live results for each release are recorded in [task-end validation](task-end-validation.md).

The required product loop is: discovery → research → decision → safe action → verified outcome → reusable memory → later reuse.

| # | Requirement | Unit | Acceptance | Live |
| --- | --- | --- | --- | --- |
| 1 | Capture exact identity right after creating a resource, before other work | noting returns identity only | compact registration | `capture-order` (both hosts) |
| 2 | Task-end review runs during ordinary work that never mentions uncamp | — | — | `stop-loop` phase A `unprompted_review` (both hosts) |
| 3 | Discover older project leftovers beyond records; history is read-only | previous sessions read-only; history pages | status history opt-in read-only | `project_cleanup_smoke.py automatic-review / explicit-cleanup` |
| 4 | Uncertain resources are recorded as unresolved in task state, never only in chat | uncertain lifecycle without decision | unresolved without decision cannot close | `uncertain` (both hosts) |
| 5 | Decisions: stop / keep / handle; keep needs user words; URL/status ≠ keep | stop decision alone cannot close | stop/keep/decoy closure | `keep-loop`, `stop-loop` |
| 6 | Irreversible native actions need the user's approval naming exact identities | irreversible approval | irreversible approval, nested, version | `docker-loop`, `simulator-loop` `irreversible_recorded_with_approval` |
| 7 | Safe action: identity-checked stops; replacement never signalled | changed identity never signalled; tree stop | identity mismatch never signals | `stop-loop`, `capture-order` service state |
| 8 | Disk retirement: exact-path approval, fingerprint, protected paths, Trash | trash tests | exact approval/fingerprint; forgetting; concurrent moves; native Trash | `smoke.py approved-trash` |
| 9 | Verified outcome; closure refuses missing decisions/evidence/unresolved | generic resources; review vs unresolved | finish requires reconciled review | every live case `closed` |
| 10 | Reusable memory written for any outcome without a user correction, linked per resource | closure requires memory link | learn without correction then reuse | `stop-loop`/`keep-loop`/`docker-loop`/`simulator-loop` phase A `note_written`, `all_decided_linked` |
| 11 | Later session finds, reads (verifies) and cites the note; stale reads do not count | guidance for every outcome, reuse after read | learn then reuse in fresh connection | phase B `read_before_decision`, `cited_prior_note` |
| 12 | Cross-agent memory: one host writes, another host reuses | — | separate MCP processes | every chain in both orders (Claude→Grok, Grok→Claude) |
| 13 | One note per resource; no uninformed duplicates | concurrent creation cannot overwrite | duplicate guard after concurrent create | phase B `no_duplicate_note` |
| 14 | Task state vs resource memory stay separate; memory never grants approval | noting never writes a preference | trash approval does not override keep | `keep-loop` (keep from memory still needs quoted user words) |
| 15 | Real native coverage: Docker image/container | — | — | `docker-loop` `image_removed`, `no_fixture_containers` |
| 16 | Real native coverage: iOS simulator device | — | — | `simulator-loop` `device_removed` |
| 17 | Nested configured projects are reported; guidance goes to the owning project | — | nested projects | — (dogfood finding; mechanics only) |
| 18 | Running version visible in status | — | version in status | — |
| 19 | Harness UI: inline recorded-resource table | — | — | `ui-resources` (both hosts) |
| 20 | Harness UI: internal-editor memory flow, no external editor | memory edit baseline | memory edit preparation, no UI surface | `ui-edit` (both hosts) |
| 21 | Cost: per-run host token usage and uncamp payload estimate | diagnostics isolate scopes | diagnostics without extra calls | `usage` and `calls` in every live row |
| 22 | Install/uninstall ownership, opt-outs, worktrees, state symlinks fail closed | setup, config, project root tests | install/opt-out/worktree tests | — |

## Not covered live

Codex live runs are deferred while its quota is limited; Claude Code and Grok Build are the live hosts for this release. Shared-resource consumers across real multi-service Compose stacks and billed-cost comparison against a no-uncamp baseline are not yet measured. Abrupt termination before task end cannot be covered without hooks.
