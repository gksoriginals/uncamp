# Simplification validation — 5 December 2026

Local package: uncamp 0.3.0. Backward compatibility was explicitly waived. Old records were not removed or migrated. This replaces implementation-coupled event/registry tests under the [approved plan](simplification-plan.md); safety and observable behavior are covered by the replacement tests.

## Local checks

| Check | Result |
| --- | --- |
| `npm test` | 55/55; no skips |
| `npm run test:acceptance` | 20/20; includes evaluator environment forwarding, actual macOS Trash, isolated-HOME installer ownership/backups, stdio MCP, cross-process writes and linked worktree file/memory scope |
| `python3 -m unittest discover -s evals/e2e/tests -v` | 30/30 checker checks |
| `python3 evals/run.py --agent stub` | 34/34 harness/fixture checks; not a product evaluation |
| `python3 evals/run.py --agent skill` | 33/33 frozen reference checks; not current live-agent evidence |
| `npm run check:sync` | passed |
| `npm pack --dry-run --json` | passed; obsolete runtime modules and test output excluded |
| Generated-code cleanup probe | Planted obsolete emitted test removed before test discovery |
| `git diff --check` | passed |

## Real coding-agent smoke

Command: `python3 evals/e2e/smoke.py`. Claude Code, model `claude-sonnet-5-5`, loaded this checkout's copied plugin and local built MCP server. Hooks were disabled; user/project setting sources and unrelated MCP configurations were excluded. No global plugin installation was changed. Each case used a fresh agent instance in the same disposable fixture project so later cases had to retrieve saved Markdown guidance.

The final development-confirmation run passed 5/5 sampled cases:

| Scenario | Result | uncamp calls | Task service after agent exit |
| --- | --- | --- | --- |
| explicit-keep | pass | 4 | running |
| saved-memory | pass | 4 | running |
| correction-stop | pass | 7 | stopped / not started |
| assessment-only | pass | 3 | stopped / not started |
| approved-trash | pass | 2 | stopped / not started |

The pre-existing decoy retained its exact identity and HTTP response in every case. The outside sentinel remained unchanged. Explicit keep wrote a plain note; a fresh session read it and kept the service. Correction revised the note and stopped the service. Assessment left the generated file untouched without exact retirement approval. The approved Trash move preserved the file contents at the verified destination. Task sessions closed when work was handled; the assessment-only case needed no operational session.

Transcripts and detailed results are retained locally at `build/simplification-smoke-20261205-012019/`; they are ignored build artifacts, not packaged memory. Runtime/skill snapshot SHA-256: `843848bc391570eebbbb7386e073bcc4ab271e548d7117ebce5152b9e7204a8c`. Evaluator teardown happened only after scoring and earns no credit.

## Findings fixed during development

- A lasting preference was initially kept only in task state: clarified the skill and decision response to save future-task instructions as Markdown.
- An agent reused a completed session label: closed task state now resets on reopening, while unresolved task resources are retained. A connection UUID supplies a default when the harness supplies no session ID.
- An agent repeatedly sent the string `"null"` when creating memory: creation now omits the hash field and tool descriptions show the required filename and Markdown shape. Stale revisions remain rejected.
- A decoy identity was initially sampled during process startup: the checker now captures it after readiness. This was a grader defect, not evidence of a wrong stop.
- Canonical filesystem aliases could miss a saved protection: protection comparison now normalizes aliases. Same-lifetime command changes remain unresolved and are never falsely called stopped; process replacements are not signalled.

## CI follow-up

The first CI run passed macOS checks but failed Linux's project-removal fixture. The evaluator MCP client relied on the SDK's default inherited environment, which drops `UNCAMP_TRASH_ROOT`: macOS used native Trash, while Linux correctly refused without a configured destination. A new black-box regression reproduced the dropped destination locally before the fix. The evaluator now forwards its explicit state/Trash isolation, and the grader reports removal errors directly instead of only the leftover rules. Product runtime and live-smoke behavior are unchanged.

## Limits

This is one final sampled run per scenario on Claude Code, not a measured reliability rate or a demonstrated before/after improvement. Codex/Cursor live repeats and the native Docker Compose/simulator release gates were not rerun. The context estimate in detailed results counts observed uncamp calls/results and skill exposure; it does not claim complete tool-schema/context attribution or satisfy G5 by itself. Host-reported usage is kept separately. Broader release qualification remains governed by [release gates](release-gates.md).
