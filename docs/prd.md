# Trace — PRD v0.2

> **Implementation note (21 November 2026):** This PRD contains product intent and historical design detail, not a complete description of the current app. The current checkout uses `default` / `record_only`; the app's Run is review/proposal-only and does not execute Trash; consent and enactment belong to the coding-agent harness. Local memory refresh runs every 15 seconds while active, and optional agent review is hourly while the app process runs. Current code boundaries are summarized in [engineering.md](engineering.md) and [app/README.md](../app/README.md). Where a section describes a different behavior or an unimplemented flow, treat it as proposal/history rather than current behavior.

**Current direction — [ADR-0032](adr/0032-plain-language-item-instructions.md):** Item / Actions replaces the category/behavior/why model. A short plain-language action projects each item's full detailed instruction; saving action edits starts a scoped agent memory update with an inline loading icon. Explicit user instructions establish ongoing authority within scope and conditions, without recurring confirmation. Preserve history, evidence, consumers, fingerprints and consent; defer their app presentation. Harness judgment interprets the instructions. Retire category summaries, Prepare Home and the mandatory completion checker. The sections below are updated where applicable; older cited ADRs retain historical context.

**Status:** skills/app split, automatic local refresh and two-way sessions revision; supersedes v0.1. Product decisions in §13 are locked by [ADR-0002](adr/0002-locked-product-decisions.md). How the skills ship is [ADR-0014](adr/0014-v1-install-unit.md). · **Owner:** Gopi · **Updated:** 21 November 2026 (IST) · what/why vs harness how [ADR-0054](adr/0054-what-why-harness-chooses-how.md)

Trace is the chosen working name. A closely adjacent AI-agent analytics app and another macOS app already use it; qualify or revisit the public name before launch. Do not assume an unqualified `trace`, `trace-cli` or `tracecli` command is available. This document defines a new product, not another phase of Shed.

## 1. One-line pitch

**Trace is storage hygiene inside your coding agents, with an app that shows what happened, resolves doubtful decisions and runs a deeper pass when needed.**

## 2. Why

**Problem.** Project work accumulates builds, environments, dependencies, worktrees, containers, models and data. A cleaner inspecting them afterward cannot reliably know why they exist, what still depends on them or what it costs to recreate them. Age and size are not proof of disposability.

**Why now — product hypothesis, not user research.** Coding agents both create this storage and know the task that created it. Capture that context during work rather than reconstructing it from filenames later.

**Why skills beat cleaners.** Hygienic setup prevents unnecessary copies and unmanaged installations. Session-end cleanup resolves temporary leftovers while context is fresh. Memory preserves the reason for everything that must remain. The app is the review and recovery surface, not the primary cleanup engine.

### Lessons from Shed that shape Trace

- **A full run as the only option burned too many tokens.** This is Gopi's product lesson, not a measured cost-reduction claim. Trace moves everyday work into in-session skills; Home reads local outcomes; deep Run is an explicit fallback/catch-up. The user picks the coding agent. Trace does not set a token or time cap. It shows the usage that Run reported.
- **The app needs two-way communication with its coding agent.** Gopi reported crashes associated with the old lack of two-way communication; this document does not claim a separately diagnosed crash root cause. Trace must maintain a **persistent, resumable, bidirectional session** for app-agent work: streaming events, follow-up messages, permission/questions, explicit terminal states, deadlines, clean cancellation and recovery. No one-shot fire-and-forget process call that leaves the UI guessing or the child process orphaned. The protocol is a reliability requirement, not a claim that streaming alone prevents crashes.

## 3. Who

Start with Gopi using Cursor and Codex on his Mac, across coding projects and data-intensive work surfaces. Claude and Gemini are later adapters. Expand to other agent-heavy developers only after dogfood establishes usefulness and trust. No interviews, market-size claims or measured user outcomes are assumed. The minimum system is macOS 14.

## 4. Product contract — skills do the everyday work; the app supervises

**Locked split:** skills are not just suggestions for the app to execute later. They work inside coding agents during project work. The app configures that behavior, shows its outcomes and handles uncertainty; a separate, more token-intensive Run catches up or investigates deeply. Opening Home must not start a model call or scan.

**Mental model:** (1) Trace supplies **what/why** (including storage hygiene and spotting repeated expensive agent work worth making cheap to re-run)—clear and simple, not dumps; (2) one default behaviour is always find, decide, and record; optional per-project **`record_only`** forbids Trash while consent still gates every removal in **`default`** ([ADR-0059](adr/0059-collapse-discovery-full-record-only.md)); (3) the coding agent harness chooses **how**—which of its available capabilities to use meaningfully, how to present work among the UX options it has, and what fits this codebase—like any plugin ([ADR-0054](adr/0054-what-why-harness-chooses-how.md)); (4) the agent keeps Trace memory updated when cues and situations change. Trace does not hardcode mechanisms, tools, hooks, or UX surfaces. When find surfaces a project-work class without usable memory, the agent researches it, reviews the repo, writes a kind-scoped instruction, and **locks** that policy until conflict—for every kind, not only worktrees ([ADR-0047](adr/0047-unknown-kind-research-and-lock.md)). Shared code stays thin safety/enact helpers, not kind-specific policy engines; coded worktree assessor/remove scripts are retired ([ADR-0048](adr/0048-retire-worktree-assessor-scripts.md)). Whole-agent skill installs still **no-op** unless the project is Trace-configured (index or local preferences / `skills_may_act`). The plugin loop drains hooks and enacts locked hygiene plans when mode is `default` (Trash, prune, replace, consolidate, tool-native—not Trash-only); linked worktrees share the primary project ([ADR-0049](adr/0049-full-plugin-enact-loop.md), [ADR-0059](adr/0059-collapse-discovery-full-record-only.md)). Thin shared helpers cover find signals, rescue-before-Trash, exact path+fingerprint standing consent, honest moved-vs-free-space accounting, and deep folder fingerprints ([ADR-0053](adr/0053-find-rescue-consent-space-fingerprints.md)). Ask in the coding harness when unsure; emptying macOS Trash is the user’s job.

### The three skills and their shared Decide-later contract

1. **Hygienic setup — prevent avoidable storage and repeated agent cost.** The skill runs while the coding agent works. It first **nudges find**: the coding agent uses its own tools and project memories to surface Trace-relevant storage (in-tree and evidenced related stores outside the repo when relevant) **and** work the agent is about to repeat expensively when a cheaper re-run would do. It then **nudges decide** what outcome is needed. The harness chooses the mechanism ([ADR-0054](adr/0054-what-why-harness-chooses-how.md)). The current user request governs the task; memory informs context and cleanup suggestions but never blocks requested work. Before a build, install, environment, container, model or data setup, it nudges the user and asks unless the current request or prior consent clearly covers that exact item/setup. It looks up the healthiest, most efficient current practice for that tool version and supplies short, clear outcomes; the harness decides whether and how to surface them among the UX options it has, and which of its capabilities to use. It performs the setup the user approved, avoids needless copies, and records the decision plus the change: what changed, why, where, how to recreate/reverse it and which project depends on it. Later sessions recheck the recorded decision against current intent and conditions. Containers or shared stores are not automatically the smallest/best option. Local dogfood `scripts/install-app.sh` replaces exact owned build/app paths in place without Trash ([ADR-0044](adr/0044-install-app-no-trash.md)); skills own find→decide for obsolete products.
2. **Session-end cleanup — leave the work surface tidy.** Same find→decide nudge: surface leftovers with the harness’s tools and memories, then decide. Use the session's context to clean disposable leftovers within the user's explicitly approved scope/host permissions, rather than requiring an app run. Before a removal, nudge the user and ask. The skill may remove something without asking again only when the user approved that exact item before. Uncertainty, criticality or shared-consumer ambiguity goes to **Decide later**, never a guess. Reuse the path/current-use/source protections and Trash/journal semantics through a small shared action boundary; skills must not need the app UI to be open.
3. **Memory writer — preserve provenance and useful lessons.** Write compact artifact/lifecycle events, important local setup changes, actual cleanup outcomes, skill-run coverage receipts and salient evidence-backed lessons. Any observed change in Trace's behavior for a resource type triggers investigation and a memory update/correction in the same work session. Separate observed/verified/inferred facts; preserve corrections and successful practices, not every file/command. The app consumes the same local evidence as ground truth, not an independently maintained summary universe.

**Uncertainty defaults to asking in the coding harness** ([ADR-0049](adr/0049-full-plugin-enact-loop.md)). A thin deferred note/notification may remain when the user postpones; it is not a required multi-click cleanup path. Legacy **Decide later** is a durable local queue Each item has a stable ID, project/agent/session, affected artifact or action, why it is doubtful, known bytes/completeness, evidence references, what would resolve the doubt, first/last observed time and status. Deduplicate repeated reports; a new observation updates evidence, not notification count. Proposed states: open, planned, deferred, kept, resolved or stale. Nothing is deleted because a queue item is old. A resolved item's outcome remains in local records; meaningful outcomes appear in Trace.

Skills work without the app. They are three portable Agent Skills — hygienic setup, session-end cleanup, and the memory writer — that share one set of schemas, scripts, and safety rules. Descriptions name the concrete situation so the skill can start without the user asking. Install copies them into that host's own skills folder and writes one removable rule into the project's `AGENTS.md`, `.cursor/rules/trace.mdc`, and `CLAUDE.md`. A project that opted out does not get that rule.

Stop, session-end, and SessionStart wake hooks are on by default for Cursor, Codex, and Claude Code where the host supports them. A Stop/SessionEnd hook only enqueues work, well under a second, onto `~/.trace/hook-queue.jsonl`. It never cleans up. SessionStart may inject additional context when cues or signal diffs are pending. Session-end must drain the queue and enact locked plans when mode is `default` ([ADR-0049](adr/0049-full-plugin-enact-loop.md), [ADR-0059](adr/0059-collapse-discovery-full-record-only.md)); the app may also consume hints while open; a Run also reconciles relevant project resources when no hook arrived. Memory is written during the work or at the end of a turn. There is no MCP server. Versioned files with atomic writes are the store. The install unit is the per-harness plugin bundle plus `./skills/install.sh`, which writes skills, the rule, and the hooks in one step and can remove them. [ADR-0014](adr/0014-v1-install-unit.md).

### App information architecture

Owner revision, 14 November 2026 ([ADR-0015](adr/0015-unified-activity-home.md)): one cross-project **Trace** Home. No History, per-project detail, raw memory browser, or separate queue/result/recovery destination. Projects remain selectable during Setup and manageable in Settings; project names are contextual labels rather than navigation surfaces.

| Surface | Its job | It must not become |
| --- | --- | --- |
| **Setup / Settings** | Agents and skills, project/root/category selection, per-project opt-out, appearance theme selection (System / Light / Dark), protected paths, retention and essential preferences. Settings presents as a centered modal window overlay over Home. | Repeated setup, budgets or automatic cleanup authorization. |
| **Trace — default** | Project cards with Item / Actions, meaningful item names and 2–3 wrapped action lines. Inline Edit saves through the selected agent with a loading icon; the detail button reads/edits the full latest memory locally. Ellipsis menu allows unconfiguring a project from Trace (disables rules and hooks on coding agents while preserving recorded memories in `.trace/memory`). Discovered untracked projects appear in a collapsible accordion with a centered configuration modal to select specific coding agents and resources (ADR-0038). | Global chat, category/behavior/why columns, info popups, raw logs or fixed action parsing. |
| **Project discovery / refresh** | Discovered project cards inspect workspace roots (recursing up to depth 3 for nested group directories like `~/projects/Client/app-platform` and inspecting monorepo subpackages) for heavy storage footprints (`node_modules`, `target`, `.next`, `DerivedData`, `.venv`, etc.), configuring them via a centered modal with an agent checklist (ADR-0038). **Dismiss** persists in app settings (`optedOutProjects`) so relaunch does not resurrect hidden cards; Settings can restore them. In-dock bare refresh button triggers on-demand discovery. | A batch cleanup simulator or intrusive popup wizard. |

### Desktop layout

Use developer-neutral Light and Dark themes with Dr. Doom flowing imperial emerald accents on card borders and interactive elements (ADR-0035). Top chrome remains clean and minimal without redundant in-app branding; the decision bell (bare glyph with accurate pending-count badge) and settings gear reside top-right. Bottom dock hosts project discovery refresh with a rotating bare icon (ADR-0034, ADR-0036). Home cards show project/agent/reclaimed totals, collapsible candidate project discovery, and the two-column Item / Actions table. Wrap actions to 2–3 lines, with inline Edit, a detailed-memory button, and a minus control to ignore an item ([ADR-0041](adr/0041-per-item-suppress.md)). Saving an action or full memory starts the selected coding agent and shows a loading icon until a revision is saved. Reading remains local. No chat UI, global Ask, why column or info popup. Default window is 920×700, minimum 720×560. Actual cleanup retains its native safety review. Current presentation is [ADR-0032](adr/0032-plain-language-item-instructions.md), [ADR-0034](adr/0034-project-discovery-and-retiring-run.md), [ADR-0035](adr/0035-light-and-dark-mode-theme-system.md), and [ADR-0036](adr/0036-modal-settings-sonar-icon-and-clean-chrome.md).

### Skill records feeding Home

Read project memory before storage-producing work. Inspect existing resources and ask what to do with exact redundant/superseded items across builds, caches, containers, environments, models and data. Necessary task outputs do not need redundant creation permission; new installations and removals still require explicit consent. Project-specific paths and lifecycle choices belong in memory, never hard-coded into portable skills.

Session-end cleanup performs a scoped read-only inspection, proposes eligible items, queues doubt, and records results even when nothing needs cleanup. The optional structured `cleanup` extension preserves the version-1 envelope: stable operation id, actual outcome, measured bytes/completeness and exact Trash destination for moves; completed scope and inspected paths for `nothing_to_clean`. See [shared contract](../skills/shared/cleanup-records.md) and [ADR-0016](adr/0016-storage-lifecycle-records.md). Missing/partial evidence is not a clean review. Legacy prose remains readable without invented totals. Run completion and selected bytes never become cleanup savings.

### Items, actions and user instructions

Home shows Item / Actions with 2–3 wrapped action lines, Edit, detailed memory, and a minus control that ignores an item (writes `.trace/preferences.json` suppressed_items; skills skip that target until restored via the project’s Ignored items list). Paths under `.trace/` are Trace state, never cleanup candidates ([ADR-0042](adr/0042-preferences-and-trace-state.md)). Flipping **Record only → Clean up with consent** (`record_only` → `default`) writes `.trace/reconcile-hint.json` so the next Trace **skill run** (not merely opening the coding agent) re-reads Item / Actions; in `default`, session-end walks **every** current item and follows clear approvals. Enacting decisions is natural plugin behavior: the coding agent chooses when to run Trace and how to carry out decided work with its own tools/memories/checklists/scripts—not a Trace script engine or forced open. The flip itself is not Trash consent ([ADR-0045](adr/0045-full-mode-reconcile-hint.md), [ADR-0059](adr/0059-collapse-discovery-full-record-only.md)). Hooks remain enqueue-only. Meaningful item/group names replace type categories; no why column, info icon or explanation popup. Full memory includes detailed reasons, caveats, edge cases and approval scope; standing exact approvals live on `item_instruction.approvals`. Per-decision agent reasoning for review lives in `.trace/decision-log.jsonl` only ([ADR-0043](adr/0043-decision-reasoning-log.md)), not in the Home UI. Save on an inline action edit uses the selected coding agent to reconcile full memory; a loading icon becomes the detailed-memory icon when saved. A separate detail button opens the latest memory for local reading, editing and saving through the same agent. There is no chat UI. Clear changes become a new revision and short summary. The agent may clarify consequential ambiguity, but does not require a second confirmation for clear user instructions. Memory edits establish applicable future behavior, not immediate cleanup execution. See [ADR-0041](adr/0041-per-item-suppress.md).

The same table is available through the trace skill (`/trace` where the host exposes command/skill invocation). Skills use harness judgment to interpret current instructions and investigate conditions. They record changes and outcomes without a mandatory completion ledger. Uncertainty is explicit in the action and persisted to Decide-later when a choice remains unanswered; the app decision bell shows it. Preserve existing safety guards, actual cleanup receipts, evidence and full history. Their future app presentation is not designed here. See ADR-0032.

### Automatic local refresh

Ask Trace is removed. Item/action cards are self-explanatory; Inline action and detailed-memory saves use a scoped agent update with an inline loading state; there is no general chat UI. On launch and foreground activation, Trace re-reads the indexed, non-opted-out project memory corpus, including records created while the app was closed. It continues checking every 15 seconds while active, across app surfaces, pausing automatic refresh while an agent session is busy. This refresh is local-only: no model call, storage discovery or cleanup. See ADR-0030. This is implementation detail, not a promise that the product refresh interval cannot change.

### Required two-way agent session design

Use a dedicated, scope-bound Trace conversation, not a hijack of an unrelated live coding session. Persist project/agent/protocol version, session/thread/turn IDs, last handled event/cursor, scope/policy hash and pending request IDs. Keep the active transport open for interaction; a durable session can survive process teardown/reconnect without keeping an always-on model process alive. Home require neither a live agent process nor a model call.

The adapter contract includes capability/auth handshake; multi-turn send/stream; explicit input/permission replies; completion/error states; handshake, work, idle/liveness and approval-wait deadlines; bounded event/pipe queues; cancellation acknowledgement plus terminal drain; and explicit resume by ID. A heartbeat is liveness, not work progress. On timeout/cancel, interrupt first, drain/close safely, then terminate only owned helpers if needed; persist the resumable checkpoint. Never replay Execute or an approval after reconnect. Reconcile the native action journal before suggesting any continuation, recheck policy and current identity, and ask the user before resuming paid work. Fail visibly if the installed version cannot satisfy this contract; do not fall back to fire-and-forget parsing.

**First adapters are Cursor (ACP) and Codex (app-server).** Claude and Gemini are documented here so a later adapter is not a fresh research project. They are not the M0 or M1 path.

**Research checked 11 November 2026 (IST); capabilities documented, not device-tested:**

| Agent surface | Supported two-way mechanism | Continuity / cancellation / caveats |
| --- | --- | --- |
| **Claude Agent SDK** | [Streaming input](https://code.claude.com/docs/en/agent-sdk/streaming-vs-single-mode): persistent interactive input, streamed responses and permission handling. Python [`ClaudeSDKClient`](https://code.claude.com/docs/en/agent-sdk/python) supports multi-exchange sessions and `interrupt()`; The [TypeScript reference](https://code.claude.com/docs/en/agent-sdk/typescript) supports streaming `AsyncIterable` input with the streaming Query control interface, including interrupt; use the current SDK reference rather than one-shot CLI output parsing. | Capture explicit session ID and [resume it](https://code.claude.com/docs/en/agent-sdk/sessions). Drain interrupted messages before starting the next response. Do not build on removed experimental V2 `createSession` APIs or assume Python one-off `query()` supports interrupts. SDK usage/auth/branding is not identical to detecting an installed Claude Code CLI. |
| **Codex** | [`codex app-server`](https://developers.openai.com/codex/app-server/), bidirectional JSON-RPC-style requests/server requests and streamed events, default local stdio. | `thread/start` / `thread/resume`, `turn/start`, event/item updates, approval replies, `turn/interrupt` and terminal `turn/completed`. Use the installed version's schema/capabilities. Prefer stdio; no exposed unauthenticated listener. Session history is not filesystem rollback. |
| **Cursor** | Official [CLI ACP](https://cursor.com/docs/cli/acp): `agent acp`, newline-framed JSON-RPC over stdio. | `initialize`, `session/new` / `session/load`, `session/prompt`, `session/update`, `session/request_permission`, `session/cancel`; explicitly answer blocking `cursor/ask_question` and `cursor/create_plan`. Otherwise the agent can wait forever. Ask/plan modes exist; team-level MCP is not supported in ACP per these docs. |
| **Gemini CLI** | Official [ACP mode](https://geminicli.com/docs/cli/acp-mode/): `gemini --acp`, JSON-RPC over stdio; core client methods include new/load session, prompt and cancel. | Negotiate [ACP capabilities](https://agentclientprotocol.com/protocol/session-setup); use wire `session/load` only when advertised. Do not assume optional `session/resume` or `session/close` exists just because the generic protocol defines it. Mode/model changes are capability/version dependent. |

**Distribution is local dogfood until M2.** Auth, the shipping path and the public name are decided then. For dogfood, Cursor and Codex use the login the user already completed in that CLI. Codex app-server auth is acceptable for this local use. [Codex's app-server auth guidance](https://developers.openai.com/codex/app-server/#auth-endpoints) still says that authentication is not permitted for commercial or hosted services; that limit is an M2 question. The [Claude SDK overview](https://code.claude.com/docs/en/agent-sdk/overview) says third-party products need approved auth/API or supported cloud-provider methods, not an assumed right to reuse Claude subscription login/rate limits, and its embedded-agent naming is “Claude Agent”/“Claude”, not “Claude Code”. That constraint matters when Claude becomes an adapter, not for the first two. Never read/copy session tokens or credential files to make an integration work. An adapter with unmet permissions/terms stays unavailable while skills and local Home remain useful.

### Setup and onboarding

Use a compact visual stepper; merge the requested six concerns into four meaningful steps, not six obligatory text pages:

1. **Agents & skills:** official agent-logo cards, CLI installed/version and signed-in verified/unknown states; opt-in checkboxes for the three skills. Trace identifies which coding agents are used per project (Cursor, Codex, Claude Code, Antigravity, Windsurf, Copilot), and configures rules and hooks specifically for those agents (ADR-0037). Official vector logos represent each agent as visual icons instead of plain text. The user's default coding agent is used for machine-wide project discovery and basic Trace tasks only. It does not register an MCP server. Whole-agent scope covers that agent's applicable sessions; it is not permission to clean unrelated personal data. Cursor, Codex, Claude, Antigravity, Windsurf, and Copilot are supported.
2. **Projects & scope:** suggest directories from permitted agent workspace history/IDE/Git evidence and let the user select/deselect or use a folder picker. Discover projects only inside the selected roots and evidenced related stores. Show caches, builds/environments, worktrees, containers, models and project data as illustrated category cards: **all categories on by default**, individually deselectable. Category inclusion means inspect/manage, never blanket deletion permission. Shared caches remain never preselected as actions.
3. **Guardrails:** never-touch folders; narrow access and Full Disk Access only for an identified need; which coding agent an app run uses (the user picks the agent; Trace does not promise a model picker); Trash/recovery and memory-retention policy; Decide-later notifications; optional background review schedule, off by default, and only while the Trace app is running. There is no menu bar companion. There is no token budget and no time budget. Advanced options expand in place. Do not silently enable an OS notification permission, login item, scheduler or helper that survives quit.
4. **Save & first run:** concise summary of exact install/config scopes, selected roots/categories, per-project opt-outs and the provider boundary. **Save & first run** saves configuration, installs opted-in skills, verifies host trust/activation and starts a read-only first Reviewing pass. It never authorizes Execute. M1's first run only establishes/read-refreshes insights and returns Home. If no agent is ready, saving without running is an explicit fallback. Usage from that pass is shown afterwards, or “unavailable”.

### Agent-led review and memory boundary

During ordinary coding, Trace skills react when project-work storage surfaces or its role changes. They review the relevant resource and consumers without holding up development for a full sweep. Project memory stores paths, consumers, local instructions, decisions, evidence and actual review scope. A scoped clean result is useful; missing notes do not prove a complete review. Abstract, modular procedures supported by evidence may be composed as local cross-project skills. They receive project-specific parameters from memory and are reviewed through the host's normal skill flow.

An explicit app Run covers every selected project. The coding harness chooses the relevant skills, tools, research and checks based on each project's current state, reuses sound memory, fills meaningful gaps and reports partial coverage honestly. A successful agent turn alone is not a completed review. Only a separate verified cleanup proposal with evidence can become an action card; an artifact memory note never does. The app shows concise status only; raw agent transcripts go to local run log files under Application Support, not the Home UI. Token usage is not shown. Run must leave project memory notes (at least a coverage receipt) for the next pass, with `.trace/` kept out of git via local exclude. Trace still does not set a token or time cap. See [ADR-0022](adr/0022-review-first-agent-lifecycle.md).

### Run / cleanup consent — harness-owned ([ADR-0058](adr/0058-harness-owned-consent-no-app-execute.md))

- **Reviewing (optional app pass):** plan and investigate selected projects with the agent the user picked; write memory/proposals. Show concise status; raw transcripts stay in local run logs. There is no token or time budget.
- **Home Item / Actions:** policy and receipts only. Suggested cleanups are informational; the app does **not** offer Move to Trash / Execute controls.
- **Consent and enact:** the coding agent harness asks the user (or skips ask only for an exact path + fingerprint already approved). Skills enact via shared Trash helpers with fingerprint recheck. Trace provides no in-app Restore; recovery is macOS Trash ([ADR-0026](adr/0026-no-in-app-restore.md)). Nonreversible tool-native cleanup stays harness-chosen how with `tool_removed` receipts ([ADR-0054](adr/0054-what-why-harness-chooses-how.md), [ADR-0057](adr/0057-coverage-ledger-trash-risk-harness-tools.md)).

### Home decisions, feedback and optional schedules

Reviewing a Decide-later item uses its existing memory/evidence and a targeted refresh; it need not start a deep Run across the project. Keep/defer needs no model call. If investigation needs the coding agent, the user accepts that scope first, and the result shows usage afterwards. A proposed removal is approved in the coding harness, not via an in-app Execute sheet.

Insights are visual cards grouped by project: setup change, skill cleanup outcome, important kept/deferred decision, coverage or recovery attention. Distinguish **skill-originated**, **app-run** and **user-authored** events so the north star can be measured honestly. Details and editable learnings are one expansion away.

Feedback remains local and asymmetric: keep/regret can automatically make recommendations more conservative; more aggressive learned rules require confirmation. A question or dismissed informational card alone is not permission to change policy.

**Optional background schedule is a scoped review, not auto-execution.** Off by default; the user names the project and the coding agent, plus frequency and notification choice. It runs only while the Trace app process is running. Quit stops it. There is no menu bar companion, no helper process afterwards, and a missed slot is not made up by a daemon. Never start a whole-disk scan or Execute. It produces insights, Decide-later items and Actions awaiting the user. Suspend when the agent is unavailable, power or access is unsafe, or other work needs the machine. There is no budget to exhaust.

## 5. Scope

**Anything consuming local storage as part of project work is in scope for understanding and management, not automatically for removal.** This includes agent-created and pre-existing project artifacts:

- Worktrees, generated builds, environments, dependency trees and package/build caches.
- Containers, images, build caches, volumes, development VMs and simulator artifacts.
- Local models, downloaded datasets, checkpoints, generated exports and other data-intensive project surfaces.
- **Shared caches and stores**, even outside project roots. Keep per-project usage notes: known consumers, evidence source/date, recreation method/cost and explicitly unknown consumers. Count shared allocation once. **Never pre-tick shared resources.** Incomplete attribution means keep or further investigation, not unused.

Source code, original datasets, unique checkpoints and persistent volume contents may explain storage but are sources of truth, not expendable artifacts. A named category or logged creation event never establishes safety.

## 6. Non-goals

System-junk cleaning; Mail or Photos cleanup; app uninstall; duplicate-file hunting; a whole-disk size map or whole-Mac categories; CPU/RAM monitoring; silent auto-clean; automatically emptying Trash; cloud memory sync; copying competitors' implementations.

No mandatory Full Disk Access as an inherited onboarding step: request only access justified by the chosen project/store. The minimum system is macOS 14. That is a product decision, not a carried-over Shed requirement.

## 7. Memory: evidence first, compact lessons second

**Research basis.** Anthropic's [The components of agent memory](https://www.anthropic.com/research/components-of-agent-memory), published 6 November 2026, distinguishes session evidence, salient notes, navigable representations and a small injected layer. It shows why notes need source checks and corrections, why indiscriminate memory can become stale overhead, and why a wiki is not automatically better than search. This is the recent article found in Gopi's reading conversation with Sage; it is not evidence that Trace's design already works.

**Trace's proposed application, not an Anthropic-prescribed schema:**

- Preserve storage-relevant events as an append-only local provenance ledger; use explicit correction/supersession events rather than silently rewriting history.
- Maintain a compact project index and a small set of linked lifecycle/learning notes. Keep live facts such as current size in refreshed inventory instead of duplicating them as permanent beliefs. Retrieve details on demand; do not inject the entire history.
- Separate **observed**, **inferred** and **verified** claims. A lesson includes its evidence, conditions and last verification; a failed hypothesis does not become a rule just because it was written down. Preserve successful practices as well as failures.
- At a user-invoked review, approved scheduled review or session boundary, optionally reconcile notes against permitted original evidence: correct errors, merge redundancy and mark stale dependencies. This borrows the article's “dreaming” idea without committing to an always-on background process or unlimited compute.
- Current explicit user instructions are authoritative within their stated scope and conditions. Historical outcomes and unverified prose do not independently authorize cleanup. Preserve protections, current dependency checks and fresh identity verification.
- **Current user intent outranks memory.** A remembered Keep/Reuse outcome or resource-type behavior is contextual evidence from its recorded time, not a policy, permission, prohibition, or executable rule. It must not block, delay, or redirect a current explicit request. Recheck current conditions; safety rules and action-time checks still apply to cleanup.

### Minimum artifact-log contract

| Field | Meaning |
| --- | --- |
| `what` | Stable item/resource ID, understandable `name` for item instructions, canonical location/group scope, optional measured bytes/completeness and descriptive `kind`. No fixed taxonomy. |
| `action` | For item instructions, a concise plain-language summary shown in 2–3 lines; no fixed operation enum. Legacy outcome events retain their short action labels. |
| `event_type: item_instruction` | Current plain-language item instruction. Stable `what.id`, `what.name`, `what.location`, concise `action`, and full instruction/caveats/authorization in the Markdown body. Append revisions with `correction_of`; legacy behavior notes remain history. |
| `status` | Memory-note lifecycle. Home reads active behavior records; superseded records remain in the audit history but are not shown as current behavior. |
| `why` | Full instruction, purpose, caveats, consumers, conditions, evidence and actual user approval scope. The body may be much longer than the table summary. |
| `agent` | Harness and session identity. `unknown` only after the deep attribution pass still cannot name a creator. A path name is not attribution. |
| `project` | Stable project identity and owning/consuming projects; shared resources retain multiple consumers and uncertainty. |
| `created` | Creation timestamp with timezone and evidence source; distinguish observed creation from inferred age or first discovery. Unknown stays unknown. |
| `can_go_when` | Explicit lifecycle condition, such as a completed task and no remaining consumers; never age alone. |

**Proposed supporting fields:** schema/event version, event ID, observed/verified time, evidence references, last known use, tool/version, recreation recipe/cost, confidence, dependency notes, correction link and cleanup/restore outcome. Add redacted before/after setup-change events, stable Decide-later references and per-skill coverage receipts as specified above; a single last-run timestamp is not sufficient. Store redacted recipes rather than secret-bearing raw shell commands. Recipes are explanations, not authority to execute them.

**Privacy.** Keep the ledger, the project index and preferences local. Skills append to a per-project log. The app is the only writer of its database. Skills also keep the index that points the app at each project's log. No file bodies, credentials or raw command output in them. Access to original session evidence is explicit and scoped, not bulk transcript ingestion. Explain that invoking the user's coding harness may send permitted context to its configured provider; “local memory” does not mean local inference. Redact/minimize outbound context and disclose the chosen boundary.

## 8. Safety principles — carried forward, not old code

1. **Never-delete protections.** Protect system trees and volume roots; personal Documents, Photos and Mail; secrets and credentials; primary source checkouts, tracked/untracked user source, original/only-copy data; and the editable never-touch list. A protected ancestor cannot be selected as one bulk cleanup target. A generated artifact inside an eligible repository is assessed separately; the repository itself is not disposable. Protected/unknown findings may explain space, but stay locked or unticked.
2. **Same three questions for every candidate:** what does recreation cost, what depends on it now, and is it a source of truth? Unknown or incomplete safety evidence means keep pending verification. Stale age, a familiar folder name, `.gitignore` or an AI judgment is never enough.
3. **Fresh boundaries.** Restrict investigation/actions to approved project roots and evidenced related stores. Use component-aware canonical ancestry, never follow symlink escapes, and reject protected aliases. Check identity, fingerprint, tracked-source state and current use at the explicit Actions consent boundary and immediately before Trash. A changed item is skipped and reviewed again. If full safety validation cannot finish, do not act.
4. **Git and live state.** Linked worktrees follow the same research→lock Item / Actions path as every other kind ([ADR-0047](adr/0047-unknown-kind-research-and-lock.md)); there is no coded worktree assessor ([ADR-0048](adr/0048-retire-worktree-assessor-scripts.md)). When a locked instruction authorizes removal under `default`, enact with Trash then `git worktree prune` as needed—never `git worktree remove` or permanent `rm` ([ADR-0009](adr/0009-git-aware-worktree-flow.md) safety). Do not remove open/in-use artifacts; inability to establish use is not proof of non-use. The app skips linked worktrees in native Trash so Home does not half-remove without prune (agent enact). Per-project **`record_only`** ([ADR-0059](adr/0059-collapse-discovery-full-record-only.md)) never Trashes anything—agents only investigate and write Item / Actions; **`default`** enables consented cleanup.
5. **Trash, not `rm`.** Obtain one explicit consent for an immutable Actions selection and move eligible filesystem items to Trash, with a durable action journal. Never empty Trash automatically. Trace provides no Restore action; recovery, if needed, is handled through macOS Trash. Container volumes and other tool-native removals may not be reversible: keep them report-only in `trace-out/report.json` ([ADR-0010](adr/0010-report-only-channel.md)) until a separately approved recovery/action design exists — not as Decide-later `kept`, and not as Trash proposals. Never Trash Docker's VM disk or a package/model store's internals to simulate supported cleanup.
6. **Honest results.** Selected allocated size, bytes moved to Trash, tool-reported reclaimed space and measured free-space change are different values. Shared APFS blocks, snapshots and Trash prevent exact promises. Post-clean checks report passed, failed or incomplete; say “couldn't verify” rather than “everything works” without evidence. Verification that executes project code or rebuilds storage needs disclosure and consent.
7. **Bounded work, no premature constants.** Limit subprocess output, work queues, memory and model context; keep filesystem work off the UI thread. Show partial coverage and skipped counts. Stuck-session deadlines exist so a hung helper can be killed. They are not a token budget, and Trace does not set one. Do not import whole-disk benchmark gates.

## 9. Success metrics

**Approved north star:** **70% of the bytes of agent-created artifacts are removed within 30 days of creation, with zero regrets.** This is a target, not a measured result. Zero regrets means no lost work, cleanup-caused breakage or removal the user wishes had not happened; a restore request counts even when recovery succeeds.

**Measurement, locked:** the denominator is bytes of artifacts an agent created. The numerator is the bytes among them removed within 30 days of creation. Removal means an approved action took the artifact out of the working set, including a move to Trash. Shared caches count once on each side. Measured free-space change is always shown separately and is never this percentage. Attribute skill-driven removal and app-driven removal separately so the “without the app” part of the older wording can still be seen, but the percentage itself does not require the app to have been closed.

**Creators are searched for before they are called unknown.** The coding agent runs a deep attribution step over git history, file timestamps, agent session logs and transcripts, package and lock metadata, and the tool's own manifests. Whatever it can attribute with evidence gets a source in memory, the evidence ids, and a `verified` or `inferred` label, and those bytes count. A path or folder name is not evidence. A known human creator is recorded and stays out of the agent-created ratio. Only bytes still unknown after that pass stay out of both sides and are reported separately, with the sources that were checked. [ADR-0003](adr/0003-attribution-and-cursor-pin.md).

Supporting measures, initially baselines rather than invented targets:

- **Provenance coverage:** share of project-work bytes with useful purpose, ownership, lifecycle and recreation evidence; report unknown bytes explicitly.
- **Everyday overhead and catch-up effort:** Home should need no model call to render; measure skill overhead, Decide-later resolution effort and deep-run tokens versus comparable first/repeat work. These are baselines, not invented performance results.
- **Recommendation quality:** kept/unticked rate and regret/restore rate, with reasons; savings never outweigh a safety regression.
- **Home usefulness:** current cards, clear reasons, automatic memory catch-up and user review effort.
- **Session reliability:** completion/partial/cancel/timeout outcomes, orphaned owned work, correct scoped resume and duplicate/mutating replay incidents; bidirectionality is not itself proof of reliability.

## 10. Milestones and learning approach

### M0 — skills + Full plugin loop — **dogfood complete**

Three working skills in Cursor and Codex, project index, coverage receipts, install unit (skills, rule, enqueue hooks, Cursor local plugin). Uncertainty is asked in the harness; deferred Decide-later notes are optional ([ADR-0049](adr/0049-full-plugin-enact-loop.md), [ADR-0050](adr/0050-product-shape-after-dogfood.md)). Hooks only enqueue; Full session-end drains via `full_pass.py` and enacts locked plans. Claude is not an M0 harness. [ADR-0005](adr/0005-m0-phases-complete-loops.md), [dogfood-plan.md](dogfood-plan.md).

### M1 — Setup + Home — **in product use**

Visual Setup, project controls, Item / Actions with scoped agent editing, bytes-reclaimed from verified cleanup receipts, automatic local refresh. Home reads locally and stays useful offline. App Execute Trash is removed; harness owns consent ([ADR-0058](adr/0058-harness-owned-consent-no-app-execute.md)).

### M2 — Run polish + distribution

Harden bidirectional sessions on Cursor ACP and Codex app-server, gap-aware catch-up, live activity, honest outcome cards, usage. No token cap. Optional review only while the Trace app is running; no menu bar companion. Auth, distribution and the public name are decided here. Claude and Gemini stay later adapters. Cleanup consent remains harness-owned — do not revive app Execute Trash.

**No hard tests locked up front — tests added only when behavior stabilizes.** Do not port Shed's test suite, architecture assertions, fixtures, numeric scan gates or code scaffold. Use small experiments, manual dogfood and disposable fixtures while behavior is moving; add focused regressions for stable behavior and observed failures. This is not permission to experiment destructively on user data: cleanup ships only after its safety boundary and recovery are demonstrated on disposable artifacts.

## 11. Design & UX

The companion [Design & UX specification](design.md) is the end-to-end presentation/interaction source of truth: card/imagery-first Setup, default Home with Decide later, the three-stage Run, official-agent logo constraints, a full Laws-of-UX mapping and native-first per-screen component kit, automatic local refresh and resumable two-way-session states, plus memory, recovery, accessibility and all failure states. This PRD owns product scope and safety. Visual dimensions/tokens and unvalidated behavior are marked proposed, not hard tests frozen before implementation.

## 12. Assumptions and how to validate

| Assumption — not established research | Validation |
| --- | --- |
| Agents can record useful ownership/lifecycle evidence without disrupting the task. | M0: inspect real Cursor and Codex sessions, missed artifacts, extra turns and user friction. |
| Suggested directories plus explicit root selection find active projects without a whole-disk crawl. | M1: compare with Gopi's actual projects; inspect misses, nested/overlapping roots and inaccessible locations. |
| Shared-store consumers can be attributed well enough to support a decision. | M0/M1: compare notes with actual tool metadata across projects; deliberately test missing/unknown consumers. |
| Local Home insights and receipts avoid unnecessary deep runs while catch-up remains reliable. | M0/M2: compare actual host sessions to receipts; test a missed session, including an opted-in hook that did not run, plus sleeping/offline periods, scope changes and concurrent work; measure model use versus missing evidence. |
| Project-directed storage hygiene is valuable beyond Gopi. | After personal dogfood, run a small voluntary trial; observe real cleanup decisions rather than inventing market evidence. |

## 13. Locked decisions, and what is still open

Locked by Gopi on 11 November 2026. The record is [ADR-0002](adr/0002-locked-product-decisions.md).

1. **Skill autonomy.** Skills run inside the coding agent while it works. The current user request takes precedence over remembered preferences and outcomes; memory is context, not a gate on requested work. Before cleanup or install, the skill nudges the user and asks unless the current instruction or prior consent clearly covers that exact item/setup. It researches the healthiest, most efficient way and adds steps to the agent's own task checklist. Memory informs future decisions but never becomes a standing prohibition or authorization. Uncertainty is asked in the harness (optional deferred notification).
2. **Install scope.** Whole agent by default, with a per-project opt-out.
3. **Budgets.** None for now. Show what each Run used. Memory first. No budget settings.
4. **70% target.** Bytes of agent-created artifacts removed within 30 days of creation. Shared caches count once. Measured free space is always shown separately and is never the metric.
5. **Storage.** Everything stays local. Skills append to a per-project log. The app is the only writer of its database. Skills keep an index of projects and where their memory files are. The index path in the engineering doc is directional.
6. **Background runs.** Only while the Trace app process is running. No menu bar companion. No helper after quit.
7. **Distribution.** Local dogfood only. Auth, distribution and the public name are decided at M2.
8. **First agents.** Cursor (ACP) and Codex (app-server). Claude and Gemini come later. Codex app-server is fine for local dogfood; its commercial auth limits are an M2 question.
9. **Models.** The user picks the coding agent for an app-triggered run. Skills are evaluated across that agent's available models to name a best-value model per agent, scored on the model that actually ran. If only some models handle a skill well, the skill may ask for that model in a subagent. On Cursor the pin is a preference, never a gate. The skill always runs. A mismatch is not a failure. When the pin does not stick, the skill is **best effort on Cursor**.
10. **Minimum macOS** is 14.

How those skills are packaged is [ADR-0014](adr/0014-v1-install-unit.md): three portable Agent Skills, one shared core, one removable project rule, hooks that only enqueue, a plugin bundle per harness, and no MCP.

Still open, and not decided by that list:

- Which model id is best value for Cursor, and which for Codex. The rule is locked, including that a Cursor pin is only a preference. The pick waits on live evals scored against the model that actually ran, and on the agent reporting usage.
- The M2 choice of auth, distribution and public name.
- What evidence completes a shared-consumer list, and which tool-native actions can be undone.
- How long memory and journal rows are kept.
- Which judge model the evals use, and when a person labels the dev set.

## 14. What survives Shed — and what does not

**Reuse the lessons:** provenance over guesses; recreation/dependency/criticality checks; the never-touch list; confirm/action-time identity checks; Trash and explicit recovery; conservative defaults; editable preferences with asymmetric learning; bounded agent/tool output; visible cancellation/partial coverage; honest space accounting.

**Drop the product and implementation baggage:** the whole-disk Pass 2, full-computer directory index/treemap ambitions, whole-Mac categories, system-junk scope, whole-Mac onboarding/FDA assumptions, text-heavy artifact-list review, Run-as-default-home, the 1-million-entry/60-second release benchmark and its inherited hard resource/test gates. Do not copy Shed's code or tests into the fresh repository. Details that are not in the firm rules stay guesses. Trace does not carry Shed's numeric budgets forward, and it does not add its own.

## Sources and evidence boundaries

- **Product decisions:** Gopi's scope/reset/name decisions and UI/skills/app refinement (t120u and t121u) in the 11 November 2026 conversation: all project-work storage including shared caches; skills-first; opt-in agent/project skill scope, selectable project roots/categories, Home insights and Decide later, gap-aware three-stage app Run, memory-first Ask Trace and required resumable two-way agent sessions; memory reuse later; 70%/zero-regrets target; fresh project named Trace, not a rewrite constrained by Shed's tests.
- **Memory research:** Anthropic, [The components of agent memory](https://www.anthropic.com/research/components-of-agent-memory), 6 November 2026. Read in full for this draft; Trace-specific schema and maintenance choices above are proposals, not claims made by the article.
- **Prior product/safety material read:** [Shed PRD](https://github.com/gksoriginals/shed/blob/main/docs/prd.md), [UX](https://github.com/gksoriginals/shed/blob/main/docs/ux.md), [implementation/evidence ledger](https://github.com/gksoriginals/shed/blob/main/docs/implementation.md), and README on `main`. These contain historical, sometimes conflicting architecture descriptions; only the explicitly retained principles carry forward.
- **Prior scan research read:** `shed-scan-research.md`, research dated 8 November 2026 (IST), available on the working box at `/workspace/shed-scan-research.md`. Useful for path safety, accounting and bounded exploration; its whole-disk architecture and proposed benchmark numbers are not Trace requirements. It reports public documentation/source research, not a reverse-engineering proof of proprietary internals. Borrow techniques, not license-restricted implementation code.
- **Name-check evidence:** existing [Trace AI-agent analytics](https://traceanalytics.vercel.app/) and [Trace macOS meeting app with tracecli](https://traceapp.info/), checked 11 November 2026 (IST). Additional collisions include [Trace CLI for PCB development](https://docs.buildwithtrace.com/resources/cli/) and [IONSEC TRACE](https://ionsec.github.io/trace/), which uses the `trace` command. This is a discoverability check, not legal trademark clearance.

Current-row identity: one normalized location has one item row; outcomes remain history and do not generate rows. Reuse stable item ids. See ADR-0033.
