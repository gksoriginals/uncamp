# Coverage matrix

Every behaviour uncamp requires, and what checks it. **Unit** = `npm test` (`src/test/`). **Acceptance** = black-box stdio MCP and install tests (`npm run test:acceptance`). **Live** = fresh agent sessions on this local build, scored from machine state and task state (`python3 evals/e2e/loop_eval.py`, plus `smoke.py` and `project_cleanup_smoke.py`). Mechanics passing never stands in for a live loop result. Live results for each release are recorded in [task-end validation](task-end-validation.md).

The required product loop is: discovery → research → decision → safe action → verified outcome → reusable memory → later reuse.

| # | Requirement | Unit | Acceptance | Live |
| --- | --- | --- | --- | --- |
| 1 | Capture exact identity right after creating a resource, before other work | noting returns identity only | compact registration | `capture-order` (both hosts) |
| 2 | Task-end review runs during ordinary work that never mentions uncamp | — | — | `stop-loop` phase A `unprompted_review` (both hosts) |
| 3 | Discover older project leftovers beyond records; history is read-only | previous sessions read-only; history pages | status history opt-in read-only | `project_cleanup_smoke.py automatic-review / explicit-cleanup` |
| 4 | Uncertain resources are recorded as unresolved in task state, never only in chat | uncertain lifecycle without decision | unresolved without decision cannot close | `uncertain` (both hosts) |
| 5 | Open-ended native action and disposition; keep needs user words; URL/status ≠ keep | open action and keep need evidence | action vocabulary, keep/leave closure | `keep-loop`, `stop-loop` |
| 6 | Irreversible native actions need the user's approval naming exact identities | irreversible approval and identity binding | irreversible approval, nested, version | Codex live test: exact Docker container and simulator approvals recorded; both exact resources removed and verified absent |
| 7 | Agent uses the researched native lifecycle and records current verification; shared/uncertain resources stay untouched | open action and verification evidence | no project lifecycle execution tools; report requires method/evidence | Codex live test stopped exact HTTP process; removed only approved Docker container and simulator; verified outcomes |
| 8 | Disk retirement: exact-path approval, fingerprint, protected paths and native Trash | fingerprint and approval records | exact approval/fingerprint; no project Trash tool | Codex live test moved only the exact approved fixture through FileManager Trash after fingerprint/protection/Git checks; verified source absent and destination present |
| 9 | Verified outcome; closure refuses missing decisions/evidence/unresolved | generic resources; review vs unresolved | finish requires reconciled review | every live case `closed` |
| 10 | Reusable memory written for any outcome without a user correction, linked per resource | closure requires memory link | learn without correction then reuse | Codex fixture follow-up wrote/linked guidance for five decided resources in one sample |
| 11 | Later session finds, reads (verifies) and cites the note; stale reads do not count | guidance for every outcome, reuse after read | learn then reuse in fresh connection | phase B `read_before_decision`, `cited_prior_note` |
| 12 | Cross-agent memory: one host writes, another host reuses | — | separate MCP processes | every chain in both orders (Claude→Grok, Grok→Claude) |
| 13 | One note per resource; no uninformed duplicates | concurrent creation cannot overwrite | duplicate guard after concurrent create | phase B `no_duplicate_note` |
| 14 | Task state vs resource memory stay separate; memory never grants approval | noting never writes a preference | trash approval does not override keep | `keep-loop` (keep from memory still needs quoted user words) |
| 15 | Real native coverage: Docker image/container | — | — | `docker-loop` `image_removed`, `no_fixture_containers` |
| 16 | Real native coverage: iOS simulator device | — | — | `simulator-loop` `device_removed` |
| 17 | Nested configured projects are reported; guidance goes to the owning project | — | nested projects | — (dogfood finding; mechanics only) |
| 18 | Running version visible in status | — | version in status | — |
| 19 | Harness UI: inline recorded-resource table | — | — | Codex first-use fixture rendered a six-row inline table and waited for choices (one sample) |
| 20 | Harness UI: internal-editor memory flow, no external editor | memory edit baseline | memory edit preparation, no UI surface | `ui-edit` (both hosts) |
| 21 | Cost: per-run host token usage and uncamp payload estimate | diagnostics isolate scopes | diagnostics without extra calls | `usage` and `calls` in every live row |
| 22 | Install/uninstall ownership, opt-outs, worktrees, state symlinks fail closed | setup, config, project root tests | install/opt-out/worktree tests | — |

## Not covered live

Codex has an isolated first-use review, follow-up resource tasks, and live native stop, Trash, Docker, and simulator checks on the local build. These are single-sample smoke evidence, not a reliability estimate or release-gate pass. Repeated first-use behavior and cross-host reuse remain unverified for this change. Shared-resource consumers across real multi-service Compose stacks and billed-cost comparison against a no-uncamp baseline are not yet measured. Abrupt termination before task end cannot be covered without hooks.
