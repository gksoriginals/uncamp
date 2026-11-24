# Trace coding-agent context audit

> **Point-in-time audit from 15 November 2026.** Several listed issues were subsequently changed in source (including review prompt construction and removal of an obsolete run-start route). Treat recommendations and observed session metrics as dated evidence, not current code descriptions. Current behavior is summarized in [engineering.md](engineering.md); verify source before relying on this audit.

Reviewed 15 November 2026. Scope: all installed skills, app-agent call sites, local helpers and evaluation transports. No additional live calls were made for this audit. Source review and the captured Codex item-edit session are evidence; there is no live Cursor or comparative cost result.

## Principal finding

The item edit was treated as a general repository coding task. Trace supplied an instruction to discover and write memory, rather than the full current item context and a straightforward edit operation. The harness then discovered skills, policy, schemas and recorder implementation, navigated history and queues, and handled avoidable I/O failures. That repeated the growing context over many model steps. The full detailed item memory is necessary; the unrelated repository workflow and implementation discovery are not.

## Measured edit evidence

The captured session had 16 model-usage events and 15 tool calls. Reported cumulative usage was 556,929 input tokens, of which 527,104 were cached input, and 4,243 output tokens. The difference is 29,825 uncached input tokens. These are cumulative provider counters, not a single 557k-token prompt and not a billing estimate; cost was unavailable.

The app-authored prompt was 3,701 characters. The session also recorded 17,921 characters of inherited base instructions and an automatically supplied 5,350-character user-context block beginning with plugin recommendations. The first model step reported 25,275 input tokens, including 10,624 cached. Tool schemas and other host context contribute to that first step; their exact independent token shares are not established by this log.

Observed tool work:

- Read the trace skill, trace-memory-writer skill, shared item-memory reference and repository agent policy.
- Searched project memory for the item's path; read current and prior notes and both complete Decide-later files.
- Read recorder help and implementation, schema and memory library code, and the entire project item table.
- Generated a UUID and timestamp through a tool call.
- Started the recorder with interactive stdin, then spent several tool/wait calls attempting to finish the input.
- Appended the memory successfully, then encountered an unnecessary global-index write blocked by the agent sandbox. The retry found the new head and correctly rejected duplicate/stale revision attempts.
- Read the project table and notes again to verify the result.

The existing-project index rewrite is now avoided by the recorder and has a regression test. This removes one observed error/retry source, but its live token savings have not been measured.

## Every production route

| Route | Context supplied by Trace | Context added or read by the harness | Finding |
|---|---|---|---|
| In-session hygienic setup | Installed skill, project rule, shared item-memory reference | Existing coding conversation, host instructions/tools/memory, affected item/evidence selected by the agent | No separate agent/model call is created by Trace. Guidance should start with affected items, not imply a whole-project memory read for every setup. |
| In-session session-end cleanup | Installed skill, project rule, current item instructions and outcome contract | Existing task context, consumers and current evidence | Reuse the task context. No new completion ledger or second investigation is needed when evidence is still current. Preserve uncertainty and execution safety. |
| In-session memory writer | Installed skill and shared v1 item-memory/receipt contract; local recorder | Agent may load format/implementation and rediscover metadata | Format/recorder discovery should not repeat on every append. Preserve detailed instructions and provenance; deterministic metadata need not consume reasoning/tool rounds. |
| `/trace` | A local Item / Actions table from the installed helper; targeted memory on request | Existing coding conversation and whichever item the user discusses | Table reads are local. Full project history is unnecessary for showing the table or editing one known item; expand related evidence when it matters. |
| Inline action or detailed-memory Save | `SkillComposer.editItemPayload`: item identity/path, base revision, edit id, edited text, memory/queue/index paths, trace and trace-memory-writer skill names, general write instructions | Full coding session in the project root, inherited repo/global context and tools; discovery steps listed above | Highest-priority mismatch. Full current memory is not directly supplied; it is rediscovered. General project context and execution plumbing dominate a small prose edit. Previous item sessions are automatically resumed, which can also carry stale/excess history into later independent edits. |
| Home deep Run | `AppModel.runInPlace` creates a fresh session per selected project, with review roots, memory/queue paths, protected paths, three skill names and inline hook hints | Native project coding context and the storage/evidence inspection chosen by the harness | Broad scope is intentional for explicit comprehensive review. Do not shrink it to the edit payload or restrict the tools needed to investigate resources. Repeated generic bootstrap text and embedded hook records can still be reduced. |
| Review-sheet agent Run | `RunView.startReview` passes all projects to one prompt, but starts the session in the first project's root | First project's inherited context plus all listed project paths | Different scoping from Home Run. This can mix unrelated projects and require cross-workspace writes/approvals. Unify review entry points around explicit project scope. |
| `RunConductor.startReviewing` | Another all-project prompt rooted in the first project | Same potential mixed context | No caller found in current source. It is an obsolete duplicate agent-start path and should be removed rather than maintained as another policy. |
| Optional background review | A fresh project review per indexed project on each enabled timer tick | Same native project context as deep Run | Disabled in the inspected settings. When enabled, it requests a full review even if the recorded state has not changed. Do not assume unchanged memory proves unchanged storage; scheduling should use evidence, not silently skip necessary inspection. |
| Agent adapter startup | Codex initializes, selects the account-supported model and starts/resumes a native thread; Cursor initializes/authenticates and starts/loads a session | Native harness base instructions, tools, configured plugins/skills and workspace rules | App payload size alone is not total context. Avoid globally stripping harness capabilities; first fix task scope and unnecessary model/tool cycles. Model choice remains the user's selected agent/account behavior. |

Current review payloads explicitly set `inlineSkillBodies: false`; the app is **not** currently pasting all three full SKILL.md files into each review prompt. The generic composer still has an unused default `true`, which is a future accidental-inlining risk, not the cause of the observed edit usage. It also contains legacy skill-name alias/bootstrap machinery no longer needed by these callers.

## Zero-model and evaluation paths

Home refresh, current-table projection, detailed-memory reading, the recorder, queue helpers, installer and enqueue-only hooks do not themselves create model calls. A model may choose to invoke some helpers from an existing session; their tool outputs then become context in that session. Hook text is a hint, not a reason for an independent paid run.

Live evaluation transports intentionally receive the selected task and visible fixture session/files/evidence, with gold/stub outcomes withheld. They run in isolated fixture workspaces. Reference/stub evaluators are local deterministic checks, not measures of coding-agent judgment or current skill invocation. Keyword-trigger scoring and fixture-specific planners have been retired from installed skills and retained only as historical reference material.

## Usage visibility gap across calls

Item saves retain/report observed usage, including cached input when available. `SessionSupervisor` currently discards `.usage` events; Run history stores `usage: nil`, and review-sheet/conductor paths reset usage to unavailable. Background review likewise does not retain a useful usage record. This is an observability defect: a costly Run can appear cheaper only because its usage is hidden. Usage capture must be shared across all app-agent paths before comparing their costs.

## Recommended changes, in order

1. Give item edits the complete **current affected item's** instruction and user change directly, plus relevant pending-choice context and a base revision. Keep caveats intact. Leave unrelated project notes, other item rows and routine codebase policy out of that task. Expand related history/evidence only when it is actually needed.
2. Keep native harness judgment. Do not solve this with fixed token caps, a fixed action parser, globally disabled tools or removal of safety context. Eliminate schema/recorder/UUID/time/stdin discovery from model reasoning through a known shared persistence interface; any change in writer orchestration needs an explicit design decision preserving the skill-owned memory contract.
3. Treat a new save as a new edit task; resume an interrupted task deliberately rather than automatically importing a previous edit's exploration into every later save.
4. Unify production review entry points, remove the unused conductor starter, and refer to hook-queue paths rather than preloading a fixed tail of records. Deep Run still investigates the full selected scope using normal harness tools.
5. Capture real usage consistently for edits, Run and optional background work, including cached input and unavailable cost. Preserve the distinction between task prompt size, per-step input and cumulative usage.
6. Make ordinary skill reads progressive and item-scoped. Keep full relevant instructions accessible and let the agent decide when shared dependencies/history require expanding context. Do not replace the removed completion checker with a new rigid context checklist.

The audit establishes the causes above from source and one observed session. It does not establish a percentage improvement for a proposed replacement, a live Cursor result, or a general skill-quality claim. No compact/tool-less agent replacement or context cap has been introduced as part of this review.
