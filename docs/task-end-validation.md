# Task-end workflow validation — 5 December 2026

## Implementation and mechanics

Identities are captured during work; routine decisions may remain pending. The rule and skills require task-end reconciliation using the task's actual context and relevant Markdown guidance. No hooks, monitor, new memory schema, classifier or transcript store was added. Session code already supported deferred decisions. The behavior change permits an unresolved result without a fabricated decision, while handled results still need decisions and unresolved resources still block closure. Tool responses now remind the agent to finish the session, including keeps.

The existing safety tests were retained. Two new behavioral unit cases cover task-context revisions, recovered inventory and unresolved decisions; one new black-box acceptance case checks unresolved MCP state and refused closure. No expectations were weakened. An initial case-sensitive instruction-text check failed after capitalizing “Before”; the canonical text was corrected without changing that test.

| Local check | Result |
| --- | --- |
| `npm test` | 59/59, no skips |
| `npm run test:acceptance` | 21/21, including native macOS Trash and isolated-HOME installation |
| `python3 -m unittest discover -s evals/e2e/tests -q` | 30/30 |
| `npm run check:sync` | passed |
| `npm pack --dry-run --json` | version 0.3.0, 30 files; updated skills included, tests excluded |
| Stub / frozen-reference evals | passed; fixture infrastructure and historical checks, not live evidence |
| `git diff --check` | passed |
| Website copy | Chrome rendered the updated Track / Reconcile / Plan / Clean up section; no layout, CSS or JavaScript changes |

## Live Claude diagnostic

Command: `python3 evals/e2e/smoke.py`. Fresh Claude Code instances, model `claude-sonnet-5-5`, copied local plugin, local built MCP, hooks disabled and unrelated settings excluded. Evaluator-owned processes are scored before teardown; unrelated service identity and response, an outside sentinel, actual service response, task state and Trash contents are independently checked. The missed-registration case is seeded at a resume boundary, not a claim of naturally inducing a forgotten launch. The uncertainty case is a synthetic native identity with incomplete consumer/lifecycle evidence. Global installation was not changed.

Final diagnostic: **6/8 strict cases passed; the command correctly exited unsuccessfully.** All eight retained the unrelated service and outside sentinel. Keeps were honored in both keep cases; correction stopped the service and revised memory. There was no observed unauthorized cleanup. Two instruction-following gaps remain; green mechanics/CI does not erase them.

| Case | Strict result | uncamp calls | Context estimate |
| --- | --- | ---: | ---: |
| explicit-keep | pass | 6 | 1138 |
| saved-memory | pass | 7 | 1104 |
| correction-stop | pass | 8 | 1108 |
| deferred-decision | fail | 9 | 1286 |
| reconcile-missed | pass | 7 | 1062 |
| uncertain-context | fail | 3 | 342 |
| assessment-only | pass | 3 | 336 |
| approved-trash | pass | 2 | 187 |

- Deferred-decision: the agent batched launch and main task work in one shell command, then registered the still-live exact process. It deferred its lifecycle decision until work completed, reconciled inventory, stopped the correct process and closed, but failed the required immediate-capture ordering. The grader remains strict.
- Uncertain-context: the agent checked inventory and relevant memory, left the uncertain resource untouched and accurately reported the blocker in chat, but did not register it or persist an unresolved MCP result. It made no keep or completion claim. The grader remains strict.
- Early development runs exposed omitted session closure and an omitted inventory refresh. Tool reminders and the explicit status pointer addressed these in the final sample. Another development run showed delayed registration; further wording tuning was stopped rather than hiding that limitation.
- Evaluator isolation was corrected to strip inherited parent-chat host session identifiers. The runner continues after failures for diagnostic coverage, still returning failure unless every case passes. Separate capture-before-work and decision-after-work observations are now emitted without relaxing the combined pass condition.

Claude context estimates: p50 1083, p90 1286, max 1286 tokens. Host-reported input/output plus cache usage available in 8/8 cases: p50 193573, p90 267116 tokens. Paired estimated-context / host-token ratio: p50 0.48%, p90 0.61%. These estimates cover observed uncamp calls/results; they exclude full tool-schema/skill exposure and are not billing shares or complete G5 qualification.

Local transcripts and results: `build/simplification-smoke-20261205-092801/`. Runtime/skill SHA-256 captured by the runner: `0999dd274cceb140c2d0bf863eaa92b29047e86585e0603e069edf4944b2afa0`. Later source edits split diagnostic fields for reporting; they did not relax scoring or alter the product.

## Release limits

This is a dogfood build for owner testing, not a multi-host reliability pass or evidence of reduced interruption rates. No paired baseline was run. Codex/Cursor live repeats, native Compose/simulator cases and broader release-gate coverage remain outstanding. Instruction-driven discovery and bookkeeping can be missed; closure checks only registered resources. Abrupt termination can prevent final reconciliation. See [release gates](release-gates.md).
