# uncamp PRD v8

**Owner:** Gopi · **Date:** 5 December 2026 (IST) · **Status:** User-approved project resource cleanup. See [project cleanup plan](project-cleanup-plan.md). See [workflow plan](task-end-plan.md) and the preceding [simplification plan](simplification-plan.md).

## Problem and goal

Coding-agent work leaves workloads running, artifacts on disk and setup changes without an explicit lifecycle decision. uncamp helps the agent research each resource, plan its lifecycle and clean up project resources no longer needed, including older leftovers, verifying the result before it finishes. User corrections refine that researched plan and future guidance; they are not a prerequisite for investigation or proposing cleanup. It is a harness plugin: five skills, one agent rule, a small stdio MCP server and the harness's chat. No hooks, daemon, native app, system monitor or whole-Mac cleaner.

## Responsibilities

The harness identifies resources, researches consumers and native lifecycle procedures, judges which guidance applies and performs authorized project actions. uncamp provides memory, compact task state, identity-checked process stops, safe Trash moves and installation plumbing. It does not choose lifecycle actions, execute commands from memory or infer resource identity from kinds, ports or command hashes. Port-to-PID lookup is an optional mechanical convenience, never a cross-session identity match.

Immediately after starting or creating a persistent resource, the agent captures its exact identity and continues the task. Decisions may remain pending during work; routine investigation and cleanup wait until task end. Investigate earlier when it affects the task or safety. Noting returns captured identity only, without repeating the memory catalogue.

Before the final answer, the agent reconciles commands, tool actions and project changes with its session inventory, noting missed task-created resources from exact current evidence. It considers why each resource was created, its actual use, changed consumers or dependencies and all user instructions during the task. It reuses applicable task knowledge and already-read guidance, fetching missing or changed catalogue/note details, and rechecks identity, scope and conditions before deciding, acting and verifying. Earlier decisions may change with task context. Also review project leftovers using project configuration, documentation, scoped native inventories and optional previous-session hints from `uncamp_get_status` (`include_previous_sessions: true`). This includes resources created in earlier sessions, other agents and manual work, whether or not uncamp tracked them. No whole-Mac sweep; memories and records do not define the inventory. Uncertain ownership means no action and an unresolved report, without a fabricated decision.

An explicit request to analyze or clean project resources triggers the same project review even if this task starts nothing. Assessment-only scope permits research and proposals, not execution. A general cleanup request permits supported project-native non-disk actions, not arbitrary disk retirement or overriding explicit keeps. Absence of a keep instruction calls for investigation; it is not proof of disuse. Establish exact current identity, project relationship, consumers, pending work, recreation/data-loss risk and native lifecycle before acting. Active/shared/uncertain resources and project deliverables or user data without retirement approval remain untouched. Applicable explicit keeps from current instructions, confirmed guidance or previous records are honored unless explicitly superseded; never infer expiration.

Note freshly verified project cleanup candidates in the current task. Report unresolved candidates with their exact known identity and evidence, without a fabricated decision; report identity gaps and discovery limits in chat. Previous task records remain unchanged, and their PIDs, decisions and approvals are never replayed.

Task history remains in the harness, not a duplicated transcript or event log. At every task-end or explicit resource review, including first setup and reviews with existing records, the agent consults its own project-relevant native memories through supported retrieval or already-supplied context, then verifies current project resources, researches consumers/lifecycle and proposes decisions. Native memories are discovery leads, not current identity or disk approval. Unavailable native retrieval is reported while project-based discovery continues. Reviews reuse fresh native context/evidence within the task and retrieve missing, changed or stale project-relevant memory through supported features; unchanged conversational follow-ups need no repeated search. Discovery always includes current project evidence beyond uncamp records; no adapter, private-store scraping or duplicate store is introduced. Shared resource Markdown remains the cross-agent guidance source. An unchanged explanatory follow-up after a completed review does not trigger another sweep; changed resource evidence or a new task does. Tasks that start nothing still review older project leftovers at completion. Task decisions stay in the session; lasting preferences and reusable learning go into guidance. Without hooks, closure can check only noted resources; discovery and final reconciliation depend on the agent and cannot run after abrupt termination.

## Readable project memory

One resource-named file such as `.uncamp/memory/postgres.md` contains a descriptive resource title, a short description identifying the resource, and situation headings followed by natural-language recommendations. Multiple situations may coexist. Necessary scope, conditions, sources, native procedures and user confirmation belong in the prose. No YAML frontmatter, event IDs, claim labels, harness/session attribution or mandatory empty fields.

Writes use content-hash optimistic concurrency and atomic replacement. Creation cannot overwrite an existing filename. Stale edits require reconciliation. Changed notes preserve previous text under `memory/.history/<name>/<content-hash>.md`; unchanged writes create no revision. No event graph or global index. Secrets are redacted before persistence.

User corrections supersede the affected recommendation while preserving other situations. Never invent user confirmation or rewrite confirmed preferences to justify an action. Memory is context, never permission to retire a file. The agent chooses relevance from project evidence; code does not interpret free text as an action.

Historical discovery is paginated by resource/unsupported entry, with explicit continuation and snapshot-bound cursors. Full historical evidence is fetched by session/resource reference only when needed. Summary pages preserve keep confirmations and unresolved status; records are not silently expired or pruned. Complete discovery requires following every page; incomplete coverage must be reported. Ordinary memory reads omit revision lists; revision enumeration is explicitly requested.

## Operational safety and completion

Local `.uncamp/sessions/<session-id>.json` holds noted resource identities, task decisions and verified results. A harness conversation is a lookup seed: each closed task records a next task ID, and later work follows that link into a separate task. Closed records are immutable, remain in historical discovery and never lose their receipts or confirmed keeps. Unfinished tasks resume across reconnects. Pre-successor closed records resolve a stable successor without rewriting history; already-overwritten data cannot be recovered. Status only reads this chain and never creates task records. Empty finish calls return idle without creating history. It is current task bookkeeping, not another reusable memory or mandatory audit database. Processes use PID, start time and command for fresh identity checks; generic resources use an exact native identity/location supplied by the agent. Nothing dispatches by resource kind.

A decision is `stop`, `keep` or `handle` (a project-native action). A keep requires the user's explicit words asking to leave the resource after the task, either current instruction or a confirmed note. A URL/status request or a during-task demo is not a keep. Research and apparent usefulness do not establish a keep. Shared, unrelated and uncertain resources remain untouched.

uncamp stops only an explicitly stop-decided noted process after rechecking identity. Each captured descendant is rechecked before signals; process replacements are not signalled. Stops record their result automatically. For native actions, the agent reports current completion evidence; uncamp additionally rechecks noted process state. Unclear effects remain unresolved.

Finishing signals nothing and succeeds only when every noted resource has a decision and verified completion. A still-running stop-decided process, lost keep, missing evidence or unresolved result blocks closure. The agent reports unresolved work rather than fabricating completion or permission.

## Disk safety

Disk retirement requires explicit user approval for the exact path, a measured expected fingerprint, protected-path and git checks, and an immediate fingerprint recheck. Files go to macOS Trash, never permanent deletion or emptying Trash. Additional user-protected paths and the never-delete list are honored. Symlinked state or redirected parent paths fail closed.

For a registered path or an automatically noted standalone path, exact approved Trash requests establish a missing handle decision after checking the target identity. Existing keeps or incompatible decisions must be reconciled explicitly first. This does not bypass approval, fingerprint or protection checks. Trash moves record their own verified result and destination in the session. Standalone Trash actions close their fully verified task record automatically; moves joining an existing task leave its completion to the agent. No persistent standing approval database and no second receipt-writing call. The same mechanics handle exact memory notes, exact revision directories and clearing the exact memory directory; project setup and sessions remain protected. Forgetting never silently expands to history or other records.

## Installation and scope

`npx uncamp install` configures the whole agent; `uninstall` removes owned installation files and preserves project state. The CLI otherwise only runs MCP and exposes help/version. Host config backups, ownership manifests, conflict checks, idempotence and host opt-outs remain. Installation explicitly requires a fresh agent session when newly installed tools/rules are not loaded; setup hands off to an initial assessment without cleanup permission. MCP instructions and status coverage messages reinforce review independently of the installed rule. Empty records never establish a clean project; status requests remain read-only. Project setup/removal happen through MCP. There is no global project registry.

Claude Code, Codex and Cursor are the first hosts; macOS 14+ is the target. Project opt-out takes precedence over setup. All project operations share canonical root resolution; linked worktrees share primary-project state while ordinary file actions stay in the selected checkout. All records are local.

## Compatibility decision

The user explicitly waived backward compatibility on 5 December 2026. Old tools, event formats and session schemas are replaced, not adapted or migrated. Existing files remain untouched. Unsupported old memory files are reported but never treated as current guidance or silently overwritten. This is a breaking release; no claims that old saved preferences still apply.

## Validation and release

Preserve safety, keep semantics, install ownership and concurrent-write contracts while replacing tests tied to obsolete serialization and APIs. Check unit/integration tests, black-box stdio and installation acceptance, generated surfaces and package contents. Live coding-agent tests must inspect calls and actual resource state; unit checks and fixture replays do not establish live reliability.

Measure unprompted invocation, handled leftovers, wrong actions, missed/assumed keeps and context exposure per host. Token cost is measured, never capped. [Release gates](release-gates.md) remain authoritative for broader release qualification; a local smoke is not a release-wide pass. Docker Compose, simulator and multi-host repeated checks remain necessary wherever those gates require them. Local dogfood precedes a wider release.

## Harness-native presentation

Reserve occasional 🏕️ activity updates for actual uncamp resource review, cleanup and memory operations. Do not mark ordinary coding or development, tests and publication of uncamp itself. One useful opening update is usually enough; skip redundant bookkeeping updates and repeated markers. Tool titles remain plain. Updates summarize activity, not private reasoning. Use the harness's native questions/approvals, concise Markdown summaries and tables where useful. The user's main task result comes first; verified cleanup, explicit keeps, pending approval and unresolved evidence remain distinguishable. No app, hooks, watcher or background UI service is added.

Resource-management edits open the relevant Markdown note through the coding agent's internal file/artifact editor where exposed. Never launch an external editor. `uncamp_read_memory` with `for_edit: true` returns the path/hash and preserves a baseline revision before editing; agent saves retain hash checks and revision snapshots. Manual internal-editor file saves use that editor's concurrency semantics, not MCP write validation. Unsupported surfaces show the note inline plus its full absolute file link, without claiming it opened.

`uncamp_get_status` returns recorded resources for an inline Markdown table on user request. The resources skill exposes a harness command (Claude Code: `/uncamp:resources`; other hosts can select the resources skill or ask in plain language). There is no MCP App panel, custom frontend, widget, browser page or editor UI. The coding agent generates the table in its normal response. Do not automatically dump tables during routine coding; keep task-end summaries concise. Recorded resources remain distinct from live discovery and historical hints are labeled.

Temporary diagnostics report observed MCP arguments and handler-result data, counting Unicode characters divided by four once per call. They are a rough text-footprint estimate, not actual burned tokens or billing. Full trace activity tokens are unavailable unless a host genuinely exposes scoped usage; never report unknown as zero or the whole task total as uncamp cost. Coverage excludes response/display envelopes, loaded instructions, schemas, progress prose, reasoning and replay. Counters are in-memory, per connection/project/session ID, reset on reconnect, and impose no token cap or permanent usage ledger. This diagnostic can be removed after optimization.

Where a host requests MCP progress, milestone requests emit 🏕️ progress notifications before and after handling, without model narration. Tool titles also use 🏕️. Host rendering is optional; an agent may still omit the requested narrative progress. Notifications describe requests and never substitute for verified action outcomes.

## Context cost

Routine success replies are compact; workflow instructions live in skills. The always-on trigger is short, editing instructions load only for edits, and native task context is reused rather than recorded again. Temporary diagnostics piggyback on successful calls; no status/finish call exists solely to obtain the footer. Exact measurement scope and deterministic comparison are documented in [token-cost plan](token-cost-plan.md). No token cap.

## Discovery guidance

Project-conditional examples in the session-end skill help the agent discover running work, project-managed environments/storage, checkouts/worktrees and documented generated paths, then investigate analogous project resources. These are illustrative, not hardcoded lifecycle dispatch or mandatory global probes. Unavailable providers, permissions or repositories are reported as coverage gaps; no fictional resource, automatic provider startup or claim of exhaustive cleanup. Age, parent PID, a listening port or branch divergence never establishes disposal. There are still no hooks, and instruction loading/invocation depends on the harness.
