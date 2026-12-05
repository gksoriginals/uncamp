# uncamp MCP interface

The local stdio server (`uncamp mcp`) exposes 14 tools. Skills explain when to use them. The agent judges resource identity, guidance relevance and native lifecycle actions. Memory never grants retirement approval.

| Tool | Purpose |
| --- | --- |
| `uncamp_setup_project` | Configure the intended project for the current harness |
| `uncamp_remove_project` | Disable project integration, preserving local records |
| `uncamp_get_status` | Project preferences and one session's resources; no duplicate memory payload |
| `uncamp_set_protected_paths` | Replace additional protected paths on explicit user instruction |
| `uncamp_list_memory` | Note filenames, titles and situation headings |
| `uncamp_read_memory` | Markdown, exact path, content hash and available revisions |
| `uncamp_write_memory` | Create with no expected hash, or atomically revise using the current hash |
| `uncamp_note_resource` | Note a task-created or explicitly authorized resource, returning its ID and memory catalogue |
| `uncamp_record_decision` | Record stop/keep/handle and basis; keeps quote explicit user confirmation |
| `uncamp_report_completion` | Report evidence for a native action, or an unresolved blocker |
| `uncamp_stop_workload` | Stop a stop-decided noted process after fresh identity checks; save the result |
| `uncamp_inspect_path` | Measure an exact path's fingerprint before approval; identify a note's revision directory |
| `uncamp_move_to_trash` | Retire that exact approved path with the expected fingerprint and save the verified destination |
| `uncamp_finish_session` | Close only after decisions and verified completion; signals nothing |

Project tools accept `project_path`; session operations use a stable `session_id` or the harness session ID. When the harness supplies none, the MCP connection gets a generated UUID, returned when noting; reuse that ID across reconnects. There is no process-PID session fallback. Successfully closed task state may be replaced when the same session ID starts another task; unresolved state is never dropped. Worktrees share primary state; file actions remain in the selected checkout. Opted-out, unconfigured or symlinked-state projects fail closed.

Resource notes accept a readable `name` and either PID, listening port or exact native `location`. The agent must identify what its task started or is explicitly authorized to change. The returned catalogue is a discovery aid, never an automatic resource match or a requirement to investigate immediately. Registration permits pending decisions during work. Before the final answer, reconcile task history and current context with `uncamp_get_status`, refresh the catalogue and resolve the inventory. Memories do not define the inventory. `uncamp_read_memory` gives the text the agent must interpret. A keep records the actual words as `user_confirmation`; when based on a saved note, also pass `memory_name`, whose text must contain the quote. Code does not authenticate conversation provenance; the harness must not fabricate confirmation.

Native completion uses `status: handled|unresolved` and `evidence`. For noted processes, machine state must match the decision. Unknown effects remain unresolved; reporting that status does not require a decision. A handled result still requires a decision. Stop and Trash tools record their own results, eliminating a second receipt call. A standalone Trash action closes its own fully verified session automatically; when joining an open task it returns the session ID and a reminder to finish once the other resources are resolved. Successful session closure requires every resource to be resolved; it never performs lifecycle actions.

Trash always needs `path`, `expected_fingerprint` and explicit `user_approval`. A noted file may supply `resource_id`; otherwise the action notes its exact target automatically. Shared mechanics cover ordinary files and exact memory notes, revision directories or the entire memory directory. Other durable state remains protected. Forgetting a note does not implicitly retire its history.

Host installation remains one shared Node runtime at `~/.uncamp/runtime`. Claude Code/Codex load it from their plugin, Cursor from its native MCP config. Skills and rules are generated/installed as documented in [engineering](engineering.md). No CLI fallback for project records, hooks or daemon. Removed tools and event schemas have no compatibility adapters; old files stay untouched and unsupported files are listed.

Black-box tests speak MCP over stdio using Python's standard library. Live agent smokes are separate evidence; see [evaluation guide](evals.md).
