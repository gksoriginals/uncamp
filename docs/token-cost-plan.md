# Token-cost reduction plan

Status: implemented in 0.5.0, with measurements and limits in [validation](token-cost-validation.md), 5 December 2026. Baseline: uncamp 0.4.1 (`cdc198e`). This document records the approved implementation sequence. Implement in the order below, then batch the final push and release. No backward-compatibility layer is required.

## Outcome and boundaries

Reduce unnecessary context, repeated retrieval and bookkeeping while preserving the product goal: review and handle current task resources and older project leftovers when the agent judges the user's objective complete or on explicit request. Cleanup remains agent-directed and evidence-based. Session-start context can supply the conversation ID; no per-response Stop hook requests a continuation because response boundaries do not identify task completion. No app, monitor, resource-kind dispatcher, token cap, automatic history pruning or additional memory index.

Keep exact identities, user-confirmed keeps, project/worktree boundaries, assessment-only scope, unresolved outcomes, native-action verification, protected paths, exact-path retirement approval, fresh fingerprints and Trash-only retirement. Reducing verbosity must not remove evidence needed to make or verify a decision. History and memory are discovery aids, never present identity or reusable retirement permission.

## Baseline and hypotheses

The review measured current serialized text, using Unicode characters divided by four as an estimate, not a tokenizer or billing report:

| Surface | Approximate tokens |
| --- | ---: |
| All 14 MCP tool definitions | 1,992 |
| Always-on rule, each copy | 298 |
| Session-end skill | 1,569 |
| Shared presentation instructions | 1,054 |

These surfaces are not necessarily loaded together. Host loading, caching, replay and reasoning costs require separate evidence. A synthetic 100-note catalogue was 12,314 characters; ten registrations repeat about 30,785 estimated catalogue tokens before any explicit refresh. This demonstrates response growth, not actual agent spend.

Primary hypotheses: removing repeated catalogues reduces registration payload; compact history prevents full historical records from flooding context; operation-specific instructions reduce unnecessary loading; reusing task evidence avoids duplicate research; short acknowledgements and piggybacked diagnostics reduce repeated text and calls. Do not promise a percentage reduction before measurement.

## 1. Establish inexpensive comparison fixtures

Before editing runtime behavior, capture reproducible baseline payload sizes and call shapes from this revision using the real stdio interface. Use isolated fixtures and standard-library tooling; do not start model sessions.

- Measure tool definitions, rules, skill bodies, arguments, actual emitted tool responses, and diagnostics overhead separately. Count characters exactly; label token conversions as estimates.
- Cover zero, one and many notes; repeated registration; small and long session histories; repeated resource identities; long process commands and evidence; notes with many revisions; empty status; blocked closure; memory edit; and requested inline inventory.
- Record baseline revision, fixture sizes, method and package version in a local comparison artifact. Use existing test/eval infrastructure, not a new telemetry framework.
- Treat full host usage, cached input, uncached input, output and elapsed time as separate optional measurements. Never attribute whole-session usage to uncamp or treat an unavailable value as zero.

Acceptance: deterministic fixtures expose each identified growth source and provide identical input data for the candidate revision.

## 2. Make registration and routine responses small

Owning files: `src/session.ts`, `src/mcp/server.ts`, related contract tests.

- Remove the complete memory catalogue from `record_resource_identity`. Return the session/resource IDs and captured identity required by the next action. Keep the identity capture immediate; decisions still wait until task end when appropriate.
- Remove repeated workflow paragraphs from routine success replies. Put the workflow in its skill; keep actionable errors and genuinely necessary next steps.
- Keep task state minimal: exact identities, decisions, quoted keep confirmation where required, and concise verified outcome/blocker evidence. Do not persist a second task transcript or duplicate research notes. Do not remove the state needed to recover or enforce closure.
- Keep project action recording explicit: the agent records the open-ended action, verification method and evidence after using its native tools. Do not add built-in project stop, Trash, or opaque cleanup execution tools.
- Keep disk approval and fingerprint checks explicit and separate from the agent's native Trash operation.

Acceptance: registration response size is independent of the number of memory notes; duplicate registrations do not cause repeated catalogue exposure; existing identity and closure guarantees still hold.

## 3. Retrieve history and memory progressively

Owning files: `src/session.ts`, `src/memory.ts`, `src/mcp/server.ts`, session-end/resources/memory skills.

### Historical records

- Replace the unbounded full-history response with a compact paginated discovery view. Use an explicit continuation cursor and `has_more`/equivalent indication; never present a partial page as exhaustive.
- Expose enough to identify candidates and locate their source: historical session/resource reference, name, exact recorded location, recorded outcome and relevant uncertainty. Include explicit keep text when present, including keeps stored only in old sessions, and distinguish every record as historical.
- Fetch full resource identity, decision basis and evidence only for selected historical records. Keep old records read-only. Do not automatically carry decisions or approvals into the current session.
- Never silently drop or expire old keeps, unresolved resources or earlier sessions. Repeated historical identities may be grouped for display only if source references and conflicting instructions remain discoverable; do not infer resource equivalence from names, kinds or ports.
- Choose bounded default page sizes for presentation, not a total token cap. Agents must continue discovery as required by task scope and report any coverage limitation. Pagination must not become permission to ignore older leftovers.
- Prefer extending existing status/history reading rather than creating a second history store. Finalize request/response fields before implementation tests; only add a focused detail tool if the existing status interface would otherwise become ambiguous.

### Resource guidance

- Fetch a compact catalogue when relevant guidance is not already available. Reuse it within the task; refresh when notes change, a write conflicts, task scope changes or there is reason to suspect stale guidance.
- Keep resource filenames, descriptive titles and situation headings as the first discovery layer. Read only relevant notes; do not add embeddings, a vector database, mandatory fuzzy matching or resource-kind rules.
- Return current Markdown, canonical path and content hash on ordinary reads. Make revision enumeration explicitly requested; retain hash-based writes, snapshots and baseline preparation for internal-editor edits.
- Reuse relevant note text already in the task context when still applicable. An agent-authored edit requires the current read hash; conflicts still require reconciliation.

Acceptance: a history response is bounded by its requested page, omitted records remain accessible, explicit old keeps remain discoverable, revision metadata does not grow ordinary reads, and selective reads preserve full safety-relevant detail.

## 4. Put task knowledge in the harness and shorten instructions

Owning files: `rules/project-rule.md`, `plugin/skills/`, `src/setup.ts` where installation duplication requires changes. Generate derived files with `npm run sync`.

| Information | Source of truth |
| --- | --- |
| Task narrative, why resources were created, changed dependencies and instructions | Existing agent conversation/task context |
| Reusable procedures and lasting user-confirmed resource preferences | Shared `.uncamp/memory/<resource>.md` |
| Exact noted identities, current decisions and verified results | Minimal `.uncamp/sessions/` state |
| Current identity, consumers, lifecycle effects and disk approval | Current evidence and applicable user instruction |
| Host-native memories | Optional discovery hints; confirm against applicable project guidance and current evidence |

- Do not install a host-memory adapter, write copies into each agent's private memory, require native-memory search or scrape private host memory stores. Use relevant knowledge already supplied by the harness; follow a useful pointer only when it answers a real gap.
- If context was compacted, missing, contradicted or changed, re-read the relevant guidance and re-establish evidence. Native memories cannot substitute for shared resource guidance, current identity, an exact retirement approval or a current hash for editing.
- Shorten the always-on rule to activation, immediate identity capture, task-completion review, explicit cleanup requests and essential safety boundaries. Inspect installed/generated surfaces for unnecessary duplicate activation text; do not assume a particular host deduplicates global and project rules.
- Keep one canonical lifecycle workflow. Specialized skills should explain only their own operation and reference shared safety/presentation guidance where necessary. Ensure the referenced safety requirements are actually available before an action; shorter instructions must not rely on an unloaded reference.
- Split presentation instructions by operation: ordinary cleanup summary, requested resource table, internal Markdown editing and temporary diagnostics. Do not load editor instructions for a simple stop or the full cleanup workflow just to show records.
- Clarify review boundaries: task completion and explicit project analysis/cleanup trigger review; explanatory follow-ups after a completed review do not trigger a fresh full sweep without resource-affecting work or changed evidence. A task that starts nothing can still require older-project-resource review. No time-based exemption or blanket skip for small coding tasks.
- During review, reconcile against commands and facts already established during the whole task. Investigate gaps, changes and older candidates using project-scoped evidence; do not repeat every investigation from scratch.
- Preserve native questions/approvals, internal memory editing and requested inline resource tables. No MCP panel. Reserve occasional camp markers for actual uncamp resource/memory activity; skip redundant narration and never mark developing, testing or publishing uncamp.

Acceptance: initial registration still interrupts minimally; the same fact is not deliberately copied to multiple stores; unchanged explanatory follow-ups do not demand repeated full review; older leftovers, current task changes and historical keeps remain covered.

## 5. Keep diagnostics informative without adding work

Owning files: `src/presentation.ts`, MCP response wrapper, presentation instructions and evaluator reporting.

- Do not call status or finish solely to obtain a footer. Piggyback a compact cumulative estimate on an already necessary response. In particular, a memory-edit flow must not fetch resource inventory just to display cost.
- Preserve the temporary end-of-operation estimate the user requested. Keep tool titles and the footer plain; no repeated activity prose.
- Keep the runtime metric explicitly narrow: observed argument/result text, its scope and reset behavior. Reduce repeated methodology paragraphs; document full exclusions once. Do not imply complete accounting where envelopes, diagnostics, schemas, instructions, replay or reasoning are excluded.
- Put detailed component accounting in the local evaluation report: definitions/instructions, requests, emitted responses including diagnostics, call count and optional host-reported usage. Keep exact text counts separate from estimates and monetary cost.
- Do not create a persistent usage ledger, background watcher, money estimate without verified model/cache pricing, or token cap. Reuse existing evaluation machinery.

Acceptance: displaying diagnostics adds no tool call, does not duplicate inventory, distinguishes unknown totals from zero and reports its own measurement scope accurately.

## Validation and test changes

Contract tests to retain: user-confirmed keeps including history-only keeps; exact-identity approval for irreversible native actions; exact-path approval, fingerprints and protected paths; selected checkout versus shared worktree state; opt-outs; stale writes and atomic snapshots; assessment-only behavior; unresolved/contradictory closure; untouched historical records; dormant resource registration; no resource-kind dispatch or commands executed from memory.

Implementation-coupled expectations to replace, with the user's cost-cutting decision as justification: a catalogue on every registration, full history on every status, automatic revision enumeration, repeated `next` prose and the old diagnostics shape. Replace each with compactness, explicit retrieval, completeness/continuation and retained safety-evidence checks. Do not weaken a failed safety test to make the new shape pass.

Run build/unit tests, `npm run test:acceptance`, `npm run check:sync`, evaluator checker tests and `git diff --check`. Run the deterministic comparison fixtures before and after on identical data. Stop optimization repair loops after three unexplained attempts and reassess per `agent-policy.md`.

Success criteria:

- All retained safety contracts pass.
- Registration payload remains constant as the catalogue grows.
- Historical responses and revision lists are demand-driven, with explicit discovery completeness.
- Common flows have no additional calls introduced by diagnostics or mandatory host-memory search.
- Total emitted text is lower in representative repeated-registration/history fixtures, not merely moved between fields or omitted from the counter.
- Instruction text is smaller without losing activation, older-leftover coverage, user keeps or action safeguards.

The user subsequently authorized a few paid sessions on Claude and Grok Build. Use one Claude session and Grok Build checks only; no Codex run or broad repeated evaluation. The first Grok attempt exposed an untrusted-folder MCP blocker and was stopped; permit one additional trusted Grok attempt with a non-model connectivity preflight, for three paid sessions total. Use local checks first. If the user later authorizes live comparison, use a small fixed paired case set: unchanged follow-up, one resource, multiple resources, historical/manual leftovers, history-only keep, changed task context and memory correction. Score actual resource state, action safety, retrieval completeness, call counts and component costs separately. Report sample size, failures and host/model/cache details; never call one successful run proof of reliability or attribute all host tokens to uncamp. Existing release-gate requirements remain in force; report any unmet qualification rather than silently weakening them.

## Documentation and delivery

Update `docs/prd.md` and `docs/abstraction-audit.md` as behavior changes: remove catalogue-on-note and unconditional-refresh claims, document compact history retrieval, task-review boundaries and the role of native context. Update MCP docs, skills, README and website examples wherever their described behavior changes. Do not change current product claims merely because this plan is proposed.

Finish with a concise before/after report: measured text and call differences, retained safety coverage, tests changed and why, limits of host-cost attribution, and remaining opportunities. Only claim billed savings if a controlled host measurement supports them. Batch final fixes, commit/push once and follow the existing CI/release process when implementation and release are requested.
