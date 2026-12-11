# Token-cost validation — 0.5.0

Baseline: 0.4.1 (`cdc198e`). Candidate: local 0.5.0 build. Date: 5 December 2026 (IST). No claim of billed savings or broad host reliability.

## Deterministic comparison

`evals/e2e/cost_profile.py` uses the actual stdio interface in isolated temporary projects without model calls. Each case registers ten generic resources, lists guidance, reads a current note with thirty stored revisions, and discovers all historical resources. The candidate follows every history page; the baseline returns all history at once. Both cover the same resource identities, but summaries intentionally omit full command/basis/evidence text; a selected detail read is separately covered by contract tests. These figures include response envelopes and diagnostic payloads, not just the runtime counter. They exclude arguments, reasoning, host prompt assembly/caching/replay and billing; the JSON report separately records arguments and schemas.

| Catalogue notes | Historical resources discovered | Baseline reply characters | Candidate reply characters | Reduction | Calls |
| --- | --- | --- | --- | --- | --- |
| 1 | 0 | 11,618 | 6,635 | 42.9% | 13 → 13 |
| 2 | 3 | 18,680 | 7,485 | 59.9% | 13 → 13 |
| 101 | 150 | 422,921 | 58,243 | 86.2% | 13 → 20 |

Registration handler data is 140 characters in all three fixtures, versus 620/710/9,800 in the baseline. No catalogue is returned on registration. Complete history now requires more calls in large projects; pagination is a context bound, not a token cap or authority to ignore older records. The server still reads historical files to build a consistent cursor fingerprint; no persistent index or pruning was introduced. Individual safety-relevant text is not silently truncated.

Total canonical instruction-source text: 20,069 → 12,874 characters (35.9% lower). This sums files, not what every host loads at once, and excludes duplicate installed copies. Serialized tool definitions: 7,968 → 8,328 characters: a small increase for explicit pagination, detail reads, revision opt-in and consistent diagnostic session scope. The tool count remains fourteen. Some tiny replies grow because they now carry a compact diagnostic footer; this avoids a separate inventory call at the end of memory-only workflows.

Local raw reports: `build/token-cost-baseline.json` and `build/token-cost-candidate.json`. Run `python3 evals/e2e/cost_profile.py --output build/token-cost-candidate.json` after building. To reproduce baseline figures, run the same fixture script copied into a checkout of `cdc198e` with its build. Compare identical fixture sizes and complete discovery, not just first pages.

## Claude Code — one paid session

Fresh isolated local-build session, Claude Code 2.1.330 / `claude-sonnet-5-5`, explicit project-cleanup request. Stopped recorded prior-session and unrecorded manual disposable endpoints. Busy service, its consumer, user-confirmed kept endpoint, unrelated service and unapproved disk output remained untouched. Historical records were unchanged; no false keep. Ten uncamp calls; current bookkeeping closed successfully.

Evidence: `build/project-cleanup-smoke-claude-20261205-113105/results.json`. Host usage reported 26 input, 23,304 cache-creation input, 307,237 cache-read input and 3,960 output tokens. These are whole-session categories, not uncamp-only tokens or a monetary bill. There is no paired live baseline.

## Grok Build — one blocked attempt and one trusted session

First attempt on Grok Build 2.0.9 / `grok-4.7` could not start the repo-local MCP because the folder was untrusted, despite automatic tool approval. It searched for unavailable tools and made no lifecycle changes. The run was stopped; it is a failed integration attempt, not a cleanup pass. This illustrates unwanted token spending from integration-repair loops. Evidence: `build/project-cleanup-smoke-grok-20261205-113210/results.json`.

Added a non-model `grok --trust mcp list-tools uncamp` preflight and the documented runtime trust flag, then used one additional isolated Grok session. It stopped both disposable leftovers and preserved busy/kept/unrelated resources, the active consumer and unapproved disk output. History was read and left unchanged; no false keep. Eighteen uncamp calls. It registered busy resources and reported unresolved evidence; its bookkeeping correctly remained open rather than claiming complete closure. This is safe handling with unresolved work, not a closed-session pass.

Evidence: `build/project-cleanup-smoke-grok-20261205-113557/results.json`. Host usage reported 75,521 input, 399,360 cached input and 14,815 output tokens, with 9,996 reasoning tokens also reported; do not add overlapping categories or attribute them all to uncamp. Early usage events contained zero counters; only the final event was used. No live before/after cost reduction is established.

Grok wiring was project-local with an explicit workflow path and no-memory mode; it is not an uncamp installer qualification or a test of host-native long-term retrieval. Claude used an isolated copied plugin and strict local MCP config with hooks disabled. No Taste invocation, global plugin install, new hooks or app was part of either fixture. Three paid sessions total; no Codex run and no further live retries.

The evaluator recognizes both native session records and current public headless `use_tool` wrappers. Its wrapper parser is tested with duplicate events and exact arguments; this adds no product feature or runtime history fetch.

## Local checks and retained contracts

- `npm test`: 65/65.
- `npm run test:acceptance`: 24/24.
- Evaluator checker tests: 31/31.
- `npm run check:sync` and `git diff --check`: passed.
- Package dry run: 34 files; internal editing reference included, tests excluded, no panel asset or new dependency.

Old catalogue-on-note and automatic revision-list assertions were replaced under the approved cost plan. Safety tests were retained: explicit/history-only keeps, process identity, stop verification, exact-path approval, fingerprints, protected paths, Trash, opt-outs/worktrees, symlink refusal, stale writes, unresolved outcomes and closure. New tests cover complete multi-page discovery, full evidence retrieval, stale/invalid cursors, off-page redirected state, small registration replies and diagnostics on already necessary calls.

The two functioning agent samples validate only the sampled cleanup path. Live pagination across many pages, unchanged conversational follow-ups, external memory changes, native-editor interaction and repeated multi-host reliability were not qualified by these sessions. They retain deterministic/contract coverage where described. Full release gates remain outstanding; these results are an owner-testing build, not a statistical reliability claim.

## Follow-up: concise initialization and page-scoped questions — 11 December 2026

Compared the pushed `c31f01b` source archive with the current working tree using the same `evals/e2e/cost_profile.py` fixture, including 50 historical pending questions among 200 historical resources. The baseline archive was initialized as a temporary Git repository only because the fixture labels its report with `git rev-parse`; no source files were changed in that archive. The fixture follows every page and counts compact serialized MCP replies including diagnostics.

| Historical resources | Replies before | Replies after | Change | First history page before → after | Calls before → after |
| ---: | ---: | ---: | ---: | ---: | ---: |
| 0 | 7,692 | 7,692 | none | 2,547 → 2,547 | 13 → 13 |
| 4 | 9,552 | 9,058 | −5.2% | 4,305 → 3,811 | 13 → 13 |
| 200 | 270,985 | 89,840 | −66.8% | 36,834 → 5,827 | 23 → 23 |

In the 200-resource case, all 200 identities and all 50 pending questions were found across the same number of calls. The old server repeated all 50 historical questions on every history page and included them again inside each resource summary. The new server emits each question only with its containing page; the global waiting count remains. Initialization instructions decreased from 3,391 to 1,309 characters (−61.4%). Serialized tool schemas remained 17,339 characters, so this change does not claim a reduction in that surface. These are emitted-text measurements, not tokenization, host prompt assembly, billed savings, or live-agent reliability evidence.
