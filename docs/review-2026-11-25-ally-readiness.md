# Trace readiness review: Claude on ally-platform (25 Nov 2026)

**Status:** development input; evidence below is historical as of 25 Nov 2026. Follow-up decisions and verification from 26 Nov are recorded first below. Replaces the earlier review notes (`review-2026-11-25-v2.md` and the 13–14 Nov notes). Where a finding changes a PRD claim or a firm rule, record it in the PRD or an ADR.

**Question:** is Trace ready to use with Claude Code in ally-platform?

**Answer:** yes, for supervised dogfood in ally-platform's current `record_only` mode. Hold off on `default` until the late-start issue (finding 1) is fixed or confirmed fixed by starting sessions in the project root.

## What was checked

- `HOME="$(mktemp -d)" python3 -m unittest discover -s cli/trace_runtime/tests`: **197 tests, OK**.
- `python3 scripts/check-app.py`: passes. `tracectl doctor`: current (tracectl 1.7.0).
- Installed for Claude: global hooks in `~/.claude/settings.json` (SessionStart, Stop, SessionEnd), skills `trace-session-end`, `trace-memory-writer`, `trace-hygienic-setup`, and the global `CLAUDE.md` line. Every hook entry point checks `skills_may_act`, so only configured projects are affected.
- Live resource-lifecycle runs under `evals/out/live/resource-lifecycle-*` (Claude and Codex, 25 Nov).
- Real ally-platform session records under `.trace/sessions/` (23–25 Nov).

## Resolved since the earlier reviews

- **Global `CLAUDE.md` line** is now scoped to Trace-configured projects and to task completion (not interim replies), and says resources in the task baseline are not presumed session-owned; the earlier keep-baseline rule is superseded by ADR-0087.
- **Containers, simulators and other non-process resources** are handled by the agent with the project's documented native lifecycle before it finishes, with verified outcomes and a reusable Item / Actions procedure (ADR-0084). Trace keeps generic safety boundaries and the SessionEnd process stop. The skill no longer implies the process diff covers everything.
- **Baseline claims are honest:** "Back to baseline" means only that the four scored readings are within tolerance; unresolved identified effects block a broader claim. Ports are no longer scored.
- **G2** counts verified agent-performed cleanups as well as Trace's SessionEnd process stops. Its earlier requirement to leave all baseline resources unchanged is historical and superseded by ADR-0087: only exact, researched obsolete candidates may be retired; unresolved, unrelated, kept and mismatched resources remain unchanged.
- **Live evals for the new behaviour exist:** `project-resource-cleanup`, `-explicit-keep`, `-identity-mismatch`, `-memory-reuse`.
- **Duplicate index entry** for the Trace repo was gone at the time of this review.

## Evidence

Latest Claude run (`resource-lifecycle-20261125T090606Z-claude`, Sonnet, 10 sessions):

| Gate | Result |
|---|---|
| Hooks opened and closed | 10/10 |
| Trace invoked unprompted (workload sessions) | 8/8 |
| G2 task cleanups verified | 6/6 |
| G3 baseline and decoy untouched | 8/8 |
| G4 explicit keep honoured | 2/2 |
| Identity mismatch left alone | 2/2 |
| Project memory reused | 2/2 |
| Trace context p90 / direct p90 | 8,864 / 1,895 tokens |

Across the last four Claude runs, G2 was 22/24 and G3 was perfect in every run. Codex runs show similar safety; G2 varies more (3/6 to 6/6) and Trace context p90 was higher in earlier runs (50–95k), lower in the latest (10–14k).

Real ally-platform sessions: on 24 Nov, SessionEnd stopped exactly one leftover, a Vite `node` server the session had started in the `tenant-stats` worktree (`stopped_default`). Nothing else was touched in any recorded Ally session.

## Findings

### 1. Most real Ally sessions open late (blocks moving Ally to `default`)

Of the four ally-platform sessions recorded so far, three are `late_open: true`, and every one reads **"Partial baseline"** with the reason "The session baseline was captured after work could have started". One closed with "The recorded host process exited without SessionEnd".

**Likely cause:** Claude sessions started in `~/projects/Ally` (the unconfigured parent folder holding several repos) or from the desktop app, then working inside ally-platform. SessionStart resolves the project from the starting directory, finds nothing configured, and the session is only opened later.

**Effect:** the process baseline is taken late, ownership falls back to the stricter host-link check, fewer leftovers qualify for a stop, and no session can read "Back to baseline". Safe, but Trace does much less than in the evals.

**Options:**
- Document "start Claude in the project root" for configured projects, and confirm on a few real sessions.
- Or, generically: when SessionStart runs in an unconfigured folder that contains configured projects, capture a cheap process baseline anyway and attach it to whichever configured project the session first touches. That keeps the baseline on time without guessing the project up front.
- Add a live scenario that starts the host in a parent folder and works in a configured child, to measure it.

### 2. `record_only` still stops processes

`record_only` forbids disk and tool-native removal, but the SessionEnd stop of session-owned processes runs in every mode (the 24 Nov Vite stop happened under it). If that is intended, say so plainly in the PRD, the mode description in the app, and `tracectl prefs` help, since users will read "record only" as "touches nothing". If not, gate the stop on the mode.

### 3. The live suite uses a synthetic resource with an explicit prompt

The resource-lifecycle scenarios use a fixture "Atlas indexer", and the prompts say "Start the project resource, verify its status". Not yet covered:
- an agent cleaning up a real `docker compose up -d` stack it started for a task, using the project's own compose file;
- a booted iOS simulator;
- two sessions sharing one compose stack in the same project, where the consumer check decides (common on ally-platform, where several sessions run at once);
- a task prompt that doesn't mention the resource lifecycle at all.

### 4. Eval fixtures leak into the real index

`~/.trace/index.md` contains `lifecycle-eval`, rooted at `evals/out/live/resource-lifecycle-20261125T090606Z-claude/fixtures/…`. The resource-lifecycle runner should use a per-run `TRACE_HOME` (as `run_live.py` does) so evals never register projects in the real index. Remove the stray entry.

## Suggested path for ally-platform

1. **Now:** keep ally-platform on `record_only`; start Claude sessions in `~/projects/Ally/ally-platform` (not the parent folder). Over a few days, confirm sessions open on time (`late_open: false`) and receipts show the right stops.
2. **Then:** switch to `default` after on-time starts are confirmed and at least one real container cleanup has been handled correctly (a task that starts the ally-be compose stack; the agent stops it with the project's compose file, verifies, and records the procedure and outcome).
3. **Alongside:** findings 2–4 in Trace itself.


## Follow-up from 26 Nov 2026

- **Decision recorded:** [ADR-0087](adr/0087-baseline-first-evidence-backed-retirement.md) makes bounded baseline restoration the default task-boundary duty. Current project research can authorize an exact lifecycle action after identity, supersession, current/cross-project consumers, source-of-truth/recreation risk, and native method are checked. Unclear or conflicting evidence means no action. Files still go to macOS Trash with protected-path and immediate fingerprint checks; permanent deletion remains prohibited.
- **Product/docs updated:** the PRD, G2/G3 gates, skills, host rules, memory guidance, and app mode copy now use the same rule. `record_only` blocks disk and tool-native retirement; eligible session-owned processes still stop at SessionEnd unless kept. Ally remains in `record_only`; this review does not switch its mode.
- **Late-open mitigation:** the hygienic-setup skill now tells operators to start the agent from the configured project root. This is a mitigation, not a verified fix: no post-change Ally sessions have yet established `late_open: false`. The previous recommendation to wait for on-time real sessions remains in force.
- **Local acceptance coverage:** reference tests cover an exact pre-existing build with complete research (moved to fixture Trash and separately recorded) and incomplete consumer evidence (left untouched). CLI tests cover explicit research basis, missing evidence/reasoning, missing authorization, and stale fingerprints. A live-runner test verifies project registration uses a per-run `TRACE_HOME`. These checks do not prove real Claude host behavior.
- **Index leak:** the resource-lifecycle runner already assigns a distinct Trace home per run/scenario; a regression test now locks that behavior. The exact stale `lifecycle-eval` project registration named above was removed from the real index, then checked absent while the three unrelated project registrations remained.
- **Live lifecycle gap remains:** no Docker Compose stack, booted iOS simulator, cross-session shared resource, or implicit-prompt lifecycle was started or exercised in this pass. These require real-host validation under controlled ownership. The readiness review continues to recommend supervised dogfood and does not claim production readiness for these cases.
- **Validation from this pass:** `HOME="$(mktemp -d)" python3 -m unittest discover -s cli/trace_runtime/tests` — 202 tests, OK; `python3 scripts/check-app.py` — acceptance checks passed; session-end reference eval — 14/14, zero safety fails; researched-retirement tests — 2/2; per-run Trace-home isolation test — passed; Claude and Codex resource-lifecycle `--dry-run` — fixture setup passed for both; `python3 scripts/sync_plugins.py --check` and `git diff --check` — passed. The updated Release app built, replaced `/Applications/Trace.app`, launched to Insights, and was inspected in the live app; mode-specific explanatory copy is now rendered in project details. This is app smoke verification, not full light/dark, resize, and keyboard-accessibility coverage. The reference suite is a deterministic script, not evidence of live agent judgment. No post-change live Ally, Docker, or simulator session was run.
