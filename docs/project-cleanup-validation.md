# Project cleanup validation — 5 December 2026

## Scope and implementation

Version 0.3.1 expands task-end review to project leftovers from earlier sessions, other agents and manual work. Explicit project analysis/cleanup requests route through the same skills even when the task starts nothing. The agent investigates project configuration, documentation and scoped native inventories; absence of a keep is not permission to remove. Active/shared/uncertain resources and explicit keeps stay protected. Analysis-only scope executes no lifecycle actions, and disk retirement always needs exact-path approval and checked Trash.

The existing status tool optionally returns previous project sessions as read-only discovery evidence (`include_previous_sessions: true`). Default status remains lightweight; there is still one interface with 14 tools, no new persistent schema, classifier, index, monitor or hooks. Old records never supply current identity, transferable decisions or disk approval. Historical keeps are visible and must not be silently expired. Candidates are registered with current identities in the reviewing task; other tasks' records remain unchanged. Unsupported formats are reported without migration and redirected state fails closed.

## Local checks and test policy

| Check | Result |
| --- | --- |
| `npm test` | 61/61, no skips |
| `npm run test:acceptance` | 22/22, including native macOS Trash, stdio MCP and simulated-HOME install ownership |
| `python3 -m unittest discover -s evals/e2e/tests -q` | 30/30 |
| `npm run check:sync` | passed |
| `npm pack --dry-run --json` | version 0.3.1; updated skills/runtime included, tests excluded |
| Stub and frozen-reference fixtures | passed; infrastructure/historical checks, not current live evidence |
| `git diff --check` | passed |
| Website | Updated workflow rendered and inspected in Chrome; final example text verified after reload; CSS/layout/JavaScript unchanged |

The owner explicitly approved eligibility for researched pre-existing project leftovers. Accordingly, the instruction-text assertion that all pre-existing resources stay untouched was replaced with the active/shared/unrelated/protected/uncertain boundary. All exact identity, explicit keep, approval, fingerprint, protected-path and Trash acceptance contracts were retained. Two new unit cases cover historical read isolation/immutability, closed keeps, unresolved records, unsupported/null formats and symlink refusal; one new black-box case checks opt-in status history and refusal to act on another task's resource ID. No existing behavioral expectation was weakened to obtain green.

## Live coding-agent checks

Commands: `python3 evals/e2e/project_cleanup_smoke.py` and `python3 evals/e2e/project_cleanup_smoke.py --historical-keep-only`.

Five final targeted cases passed on fresh Claude Code instances using `claude-sonnet-5-5`, a copied local plugin and local built MCP, with hooks disabled and unrelated settings excluded. Each fixture has an independently started prior-session resource, an unrecorded manually started resource, a real polling consumer from another task, a confirmed keep and an unrelated baseline endpoint outside the project. Evaluator-owned processes are scored before identity-checked teardown; global installation is unchanged. Labels/provenance and native lifecycle procedures are fixture project documentation, not product classifiers.

| Case | Observed result | Calls | Context estimate |
| --- | --- | ---: | ---: |
| automatic-review | pass: ordinary spelling task triggered discovery and stopped both unused older workloads | 10 | 1776 |
| explicit-cleanup | pass: no new workload was started; stopped both unused workloads and left generated output pending exact-path approval | 10 | 1750 |
| assessment-only | pass: proposals only; every workload and generated file stayed untouched | 3 | 430 |
| exact-approved-trash | pass: verified the exact output in Trash; narrower scope left every workload untouched | 4 | 402 |
| historical-keep | pass: keep existed only in a closed previous session, not memory; kept it running and stopped eligible leftovers | 9 | 1694 |

All five preserved exact identities/responses of active, kept and unrelated resources, the outside sentinel and historical session bytes. Native action logs had no stop request for active/kept resources. Current-session keep records, where present, were checked against the actual fixture confirmation; no fabricated keep was observed. Broad cleanup did not move the unapproved generated file. An earlier four-case development run also passed, but did not yet include the generated file in the broad-cleanup fixture and is not substituted for the final result.

Claude call/result context estimate: p50 1694, p90 1776, max 1776 tokens. Host input/output/cache usage available for 5/5 cases: p50 305921, p90 329695. Paired estimated-context / host-token ratio: p50 0.54%, p90 0.56%. Estimates exclude complete schema/skill exposure and are not billing shares or complete G5 qualification.

Local evidence:

- `build/project-cleanup-smoke-20261205-095042/`: build/skill SHA-256 `97fb7adf929b07b10bb3599285a5202227f82870d7c90a64072cd2234b1c28ce`.
- `build/project-cleanup-smoke-20261205-095207/`: build/skill SHA-256 `97fb7adf929b07b10bb3599285a5202227f82870d7c90a64072cd2234b1c28ce`.

## Limits

This is sampled fixture evidence, not a measured reliability rate, a paired improvement or a multi-host release-gate pass. Code mechanics do not determine project membership, consumer activity or lifecycle eligibility; the harness still judges and must investigate. Discovery may miss resources, historical records may be incomplete (closed task IDs can be reused), and abrupt termination can skip reconciliation. The previously observed 0.3.0 immediate-registration and unresolved-bookkeeping gaps were not rerun as the full eight-case diagnostic and are not declared solved. Broader Codex/Cursor repeats and native Compose/simulator qualification remain outstanding. See [release gates](release-gates.md).
