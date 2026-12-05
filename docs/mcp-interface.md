# uncamp MCP interface

The local stdio server (`uncamp mcp`) exposes 14 tools. Skills explain when to use them. The agent judges resource identity, guidance relevance and native lifecycle actions. Memory never grants retirement approval.

| Tool | Purpose |
| --- | --- |
| `uncamp_setup_project` | Configure the intended project for the current harness |
| `uncamp_remove_project` | Disable project integration, preserving local records |
| `uncamp_get_status` | Project preferences and current task resources; optional read-only previous-session inventory hints |
| `uncamp_set_protected_paths` | Replace additional protected paths on explicit user instruction |
| `uncamp_list_memory` | Note filenames, titles and situation headings |
| `uncamp_read_memory` | Markdown, exact path and content hash; opt-in revisions |
| `uncamp_write_memory` | Create with no expected hash, or atomically revise using the current hash |
| `uncamp_note_resource` | Note a task-created resource or researched project cleanup candidate with its current exact identity |
| `uncamp_record_decision` | Record stop/keep/handle and basis; keeps quote explicit user confirmation |
| `uncamp_report_completion` | Report evidence for a native action, or an unresolved blocker; returns the memory prompt once every resource is handled |
| `uncamp_stop_workload` | Stop a stop-decided noted process after fresh identity checks; save the result |
| `uncamp_inspect_path` | Measure an exact path's fingerprint before approval; identify a note's revision directory |
| `uncamp_move_to_trash` | Retire that exact approved path with the expected fingerprint and save the verified destination |
| `uncamp_link_memory` | Link a decided resource to the note holding its reusable guidance (read or written this task), or a no-guidance reason; leaves decision and result unchanged |
| `uncamp_finish_session` | Close only after decisions, verified completion, a discovery review and a memory link or reason for every decided resource; signals nothing |

Project tools accept `project_path`; session operations use a stable `session_id` or the harness session ID. When the harness supplies none, the MCP connection gets a generated UUID, returned when noting; reuse that ID across reconnects. There is no process-PID session fallback. Closed tasks are never replaced. They persist next_session_id; a conversation/task seed follows closed-task successors for status and new resource registration. Reuse the returned active session_id for mutations; finish returns next_session_id for later work. Explicit resource mutations against closed IDs fail; explicit finish retries are idempotent. Unfinished tasks resume across reconnects. Older closed records derive a stable successor without rewriting their bytes. Empty finish returns idle and creates no task record. Worktrees share primary state; file actions remain in the selected checkout. Opted-out, unconfigured or symlinked-state projects fail closed.

Resource notes accept a readable `name` and either PID, listening port or exact native `location`. The agent must establish exact identity and project relationship from task creation or current project research before adopting a cleanup candidate. Resources from earlier sessions, other agents or manual work are not excluded solely by creator or age. Registration returns captured identity only, not the memory catalogue. Registration permits pending decisions during work. Before the final answer, reconcile task history and current context with `uncamp_get_status`, reuse applicable task context/guidance, retrieve missing or changed details and resolve the inventory. Memories do not define the inventory. `uncamp_read_memory` gives the text the agent must interpret. A keep records the actual words as `user_confirmation`; when based on a saved note, also pass `memory_name`, whose text must contain the quote. Code does not authenticate conversation provenance; the harness must not fabricate confirmation.

Native completion uses `status: handled|unresolved` and `evidence`. For noted processes, machine state must match the decision. Unknown effects remain unresolved; reporting that status does not require a decision. A handled result still requires a decision. Stop and Trash tools record their own results, eliminating a second receipt call. A standalone Trash action closes its own fully verified session automatically; when joining an open task it returns the session ID and a reminder to finish once the other resources are resolved. Successful session closure requires every resource to be resolved; it never performs lifecycle actions.

Trash always needs `path`, `expected_fingerprint` and explicit `user_approval`. A noted file may supply `resource_id`; otherwise the action notes its exact target automatically. In either case, approval establishes a missing handle decision. A kept resource or incompatible decision must be reconciled explicitly first; existing decisions are never silently overridden. Standalone closure preserves its own historical task before the next move starts a successor. Shared mechanics cover ordinary files and exact memory notes, revision directories or the entire memory directory. Other durable state remains protected. Forgetting a note does not implicitly retire its history.

Host installation remains one shared Node runtime at `~/.uncamp/runtime`. Claude Code/Codex load it from their plugin, Cursor from its native MCP config. Skills and rules are generated/installed as documented in [engineering](engineering.md). No CLI fallback for project records, hooks or daemon. Removed tools and event schemas have no compatibility adapters; old files stay untouched and unsupported files are listed.

Black-box tests speak MCP over stdio using Python's standard library. Live agent smokes are separate evidence; see [evaluation guide](evals.md).

`uncamp_get_status` accepts `include_previous_sessions: true`, optional `history_limit` (1..100, default 20), and `history_cursor`. `previous_sessions.sessions` contains compact historical resource summaries; keeps retain their explicit confirmation and unresolved results retain their status. `unsupported_files` reports unsupported entries within the page. Each resource, empty session or unsupported file occupies a page entry. Continuation requests return only historical summaries, without repeating current inventory or preferences. Follow `next_cursor` while `has_more` is true for complete discovery; disclose incomplete coverage. Cursors bind to the historical snapshot and reviewing project/session; restart if it changes. Redirected state fails closed even off-page.

For one full record, call status with both `historical_session_id` and `historical_resource_id`, without discovery options. This returns only the historical record, not the current inventory. Discovery/detail reads never check liveness, decide what is stale, import decisions or approvals, mutate old records or guarantee complete project discovery. Closed task receipts remain intact; unrecorded resources require native discovery. Records are never automatically pruned.

## Inline review and diagnostics

`uncamp_get_status` returns recorded resource data for the coding agent to format as an inline Markdown table. It has no UI metadata or HTML resource. The resources skill invokes it on an explicit request or harness command; no table is forced during ordinary work. Historical hints can be read through status and must be labeled as historical, never fresh live status.

`uncamp_read_memory` with `for_edit: true` snapshots current content and returns its path/hash/baseline revision for internal editing. Historical revisions cannot be prepared for editing. Ordinary reads omit revision enumeration; request `include_revisions: true` when needed; the edit-preparation option is not read-only. The harness opens the returned path in its internal file/artifact editor; no OS editor is launched. Agent saves use the existing write tool and hash checks.

Tool titles are plain. Every successful response includes compact temporary diagnostics: MCP argument/handler-data characters divided by four for the current connection/project/session ID. Optional `session_id` is accepted on all tools so counters can share task scope. Counters exclude diagnostics, envelopes, loaded instructions, schemas, progress, reasoning, replay and host billing; they count observed data once and reset on reconnect. `trace_total_tokens: null` means unknown. Show the footer from the last necessary response; never fetch status just for diagnostics. Full exclusions are documented here instead of repeated in every reply.

Hosts that send a progress token receive 🏕️ progress notifications around substantive review, memory write, stop, Trash and finish requests. Completion messages concern the request, not a claim that the resource was handled; consumers must inspect its result. No token means no unsolicited progress notifications. Client notification failure cannot authorize or change an action.

## Setup, status and first discovery

Setup returns an initial assessment handoff: consult the agent’s project-relevant native memories using supported retrieval or supplied context, identify current project resources, research their consumers/lifecycle and propose decisions. Empty records are expected, not a clean-project signal. No private memory-store scraping, unrelated memory search or standing approval is introduced. Unavailable native retrieval/providers are reported as coverage gaps; project evidence can still be reviewed. Setup authorizes no lifecycle action. Installation/setup also explain fresh-session activation; an already-open chat may not load new tools/rules.

Default/first-page status includes a brief coverage warning; continuations and detail responses avoid repeating it. Status reads records, not a live inventory, and does not authorize cleanup. The server initialization instructions reference the review skill and coverage limits as a second activation surface. There are no hooks.

Every task-end or explicit project-resource review considers project-relevant native harness memories and current project evidence beyond uncamp records, whether history is empty or populated. Fresh task evidence is reused; missing, changed or stale memory can be retrieved through supported host features. No N-session counter, private-store scraping or automatic search on unchanged conversational follow-ups.
