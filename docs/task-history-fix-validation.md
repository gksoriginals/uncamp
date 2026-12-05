# Task history and review fixes — 0.6.0

Validated locally on 5 December 2026 (IST). This addresses the owner's Claude diagnosis, the subsequent illustrative-checklist request, and native-memory discovery on every resource review. No new paid agent/model sessions were run; prior limited live-session authorization was exhausted.

## Confirmed behavior

- Closed tasks persist a successor ID; new work uses a distinct task file instead of clearing old resources. The stable harness conversation is a lookup seed. Reconnects recover the same unfinished task, and repeated explicit finish calls retain the same closed result. Old receipts and confirmed keeps remain in historical discovery.
- Supported older closed records without successors derive a stable next ID without rewriting their bytes. Invalid/cyclic successor paths fail closed. Already-overwritten historical data cannot be recovered by this change.
- Status follows the current task without creating records, provides a compact records-only coverage warning and never authorizes cleanup. Empty completion returns idle without writing an empty task record. Default/first-page status carries the warning; paginated/detail reads avoid repeating it.
- Registered and standalone exact-path Trash requests establish a missing handle decision from current explicit approval. Both still check exact target, protected paths and expected fingerprint. Keeps/incompatible decisions require reconciliation; a missing resource ID cannot silently override a keep on an already-noted target.
- Consecutive standalone moves preserve independent receipts. Concurrent moves retain both results; another pending resource can leave the task open without turning a verified Trash move into a false failure. Source/result identity checks remain in place.
- Setup hands off to an initial assessment even with no uncamp records. Every task-end or requested resource review consults project-relevant native harness memories through supplied context/supported retrieval and current project evidence beyond records. Fresh task evidence is reused; changed/missing/stale information can be retrieved. No N-session counter or repeated unchanged-follow-up searches.
- Discovery examples are project-conditional, ask for analogous resources, and do not dispatch actions by kind. Missing providers, permissions or memory retrieval are coverage gaps; review can proceed on other available evidence. No automatic provider startup or unrelated/private-memory scan. Parent PID, age, port and branch divergence do not establish disposal.
- Installer output and setup explain fresh-session activation. Global/project rules, MCP initialization instructions, status and setup responses reinforce the skill without hooks or unsolicited per-turn sweeps. Actual rule loading and unprompted invocation remain harness-dependent; this release does not prove automatic pickup across all hosts.

## Local checks

- `npm test`: 67/67.
- `npm run test:acceptance`: 29/29, including native macOS Trash and cross-process stdio checks.
- `python3 -m unittest discover -s evals/e2e/tests`: 31/31.
- `npm run check:sync`, package dry run and `git diff --check`: pass. Package: 35 files, discovery reference included, tests excluded, no new dependency.

The test that expected closed-state replacement was intentionally rewritten under the owner's bug-fix request. Its replacement requires a new task ID, preserved closed bytes/keep confirmation, no inherited decisions, unfinished-state reuse and immutable finish retries. Existing approval, identity, fingerprint, protected-path, opt-out, worktree, stale-write and closure safety contracts were retained. New tests also cover legacy successor resolution, concurrent notes, same-chat reconnects, sequential/concurrent Trash receipts, kept-file refusal, read-only empty status, initial native-memory handoff and fresh-session installer output.

## Cost impact

Compared with the deterministic 0.5.0 fixtures, emitted replies (including diagnostics/envelopes) grow by about 302 characters per complete fixture because of the status coverage explanation. Registration still returns no catalogue. Every page is followed; discovery coverage is unchanged.

| Catalogue notes | Historical resources | 0.5.0 reply characters | 0.6.0 reply characters |
| --- | --- | --- | --- |
| 1 | 0 | 6,635 | 6,937 |
| 2 | 3 | 7,485 | 7,787 |
| 101 | 150 | 58,243 | 58,545 |

All canonical instruction-source files total 18,604 characters versus 12,874 in 0.5.0. The additional discovery reference and requested native-memory/recovery guidance are deliberate costs, loaded where relevant, not a claim of further prompt reduction. These sums do not establish what each harness loads or bills. Runtime diagnostics now count original caller arguments, rather than internally resolved IDs; native-memory search/reasoning costs remain outside that partial counter.

Evidence: `build/task-history-cost-profile.json`; reproducible runner: `evals/e2e/cost_profile.py`. The native-memory and discovery changes have instruction/contract coverage, not fresh live-model reliability evidence. Keep all existing broader release-gate limitations; do not present green mechanics tests as proof of exhaustive project discovery.

## CI-discovered registration race

The first Linux CI run caught a simultaneous standalone-move race missed by the initial local run: a task closed between active-task resolution and acquisition of its registration lock. The second request correctly refused to modify history but failed to register. Registration now advances to the successor when that boundary changes before any registration/action, leaving closed bytes untouched. The concurrent receipt assertion was not weakened. Eight local cross-process repetitions passed after the correction; final Linux/macOS CI must pass before release. Diagnostics attribute an operation to its returned task ID if registration advanced concurrently.
