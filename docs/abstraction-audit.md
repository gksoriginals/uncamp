# Abstraction audit

Trace is a plugin for coding-agent harnesses: skills, agent rules, a small MCP server, and the harness's own UI.
The coding agent makes the decisions; Trace's code only does mechanics the agent cannot do safely or consistently
by itself. This audit lists every runtime module and code-made decision as of 1.8.1 (after the app and tracectl were
removed), what it does, and the verdict.

Rule used for every verdict:

- **Keep (mechanics)**: stopping a process cleanly, moving files to the Trash with safety checks, reading and writing
  project memory, install/setup plumbing.
- **Replace**: the decision moves into skill guidance plus per-project memory written by the agent.
- **Delete**: no remaining caller, hook-era or app-era only, or a measurement nobody decides on.

## Modules

| Module / decision | What it does today | Verdict |
| --- | --- | --- |
| `mcp_server.py` | stdio MCP adapter, 16 tools | Keep, trimmed to the tools below |
| `memory.py`, `guidance.py` | memory events, Item/Actions, situation-aware guidance read/write, verified outcomes | Keep (memory mechanics). Guidance items now also hold per-resource end-of-task decisions |
| `core.py` | atomic writes, locks, frontmatter, redaction, record validation | Keep (mechanics) |
| `project_root.py` | project root resolution, registration, configured/opt-out checks | Keep (mechanics) |
| `approvals.py` | exact path + fingerprint approvals from memory | Keep (safety mechanic used by Trash moves) |
| `trash.py` – `move_to_trash`, `fingerprint`, `is_never_delete`, tracked/dirty git and linked-worktree refusals | safe move to macOS Trash | Keep (mechanics); exposed as MCP tool `trace_move_to_trash` |
| `trash.py` – rescue copies, only-copy risk ledger | copies before Trash so restore works; flags items whose only copy is in Trash | Delete (restore is not a requirement) |
| `trash.py` – `assess_linked_worktree`, `trash_linked_worktree` | code judges whether a linked worktree is safe to remove | Delete; the agent inspects with git and uses `git worktree remove` natively |
| `workloads.py` – `list_processes`, `identity_matches`, `executable_path`, `stop_planned` | process facts, identity check, TERM→wait→KILL of a process group | Keep (mechanics); exposed as MCP tool `trace_stop_workload` |
| `workloads.py` – `plan_stops`, `candidate_record`, host-infrastructure and baseline filters | code decides which processes are "session-owned" and should stop | Replace: the agent decides per resource from memory |
| **`trace_note_workload(keep=…)`** | agent sets a keep flag; session close skips kept PIDs | **Replace** with per-project resource memory (keep redesign below) |
| `preferences.keep_workload_kinds` / `keep_workload_kind` | "always keep every workload of kind X" | **Delete** – kind-based keeps are a hardcoded decision; replaced by memory entries |
| `preferences.py` – mode (`default`/`record_only`), host enable, suppressions | user preferences | Keep (user-set config) |
| `preferences.py` – reconcile hints | hook-era "reconcile on next pass" nudge | Delete |
| `session.py` / `session_lifecycle.py` – session record + workload notes | which PIDs the agent noted in this task | Keep, simplified (record only) |
| `session_lifecycle.py` – baselines (`.trace/state/*.baseline.z`), `capture_point`, abandoned-session sweep | snapshot processes/caches/tmp at start to diff at end | Delete (code-made "what changed" judgment; the agent knows what it started) |
| `session.py` – `score_session` health ("Back to baseline", "N off") and thresholds | code grades the session | Delete |
| `session.py` / `usage_tracking.py` – host token readers, per-session usage, CLI usage, compact status summaries | token/output accounting and the compact status feed | Delete from runtime; G5 cost is measured by the eval runner |
| `insights.py` + `trace_get_project_insights` | app Insights payload: KPIs, baseline ring, stop classification | Delete (app-era) |
| `coverage_ledger.py` | hook cue/pass receipts and hook diagnostics | Delete (hook-era) |
| `record_queue.py` + `trace_record_setup_change` | setup-change cue queue and Decide-later queue drained by review | Replace: the agent records setup decisions directly as memory items |
| `storage.py` – `LOCKFILE_NAMES` (11 names), `SIZE_SKIP_DIR_NAMES`, find signals (lockfile hashes, worktree list, top folder sizes) | hardcoded inventory used by the deleted tracectl find pass | Delete |
| `storage.py` – `measurement_cache_roots`, `default_tmp_dirs`, scratch/tmp snapshots, footprint marks, `changed_footprint` | host-wide cache/tmp probes for baselines | Delete |
| `storage.py` – `prune_trace_tmp` | permanently unlinks old `hook-worker.log` / `*.full-pass.json` in `.trace/tmp` | Delete (hook-era; see storage change below) |
| `storage.py` – `is_ephemeral_root`, `allocated_bytes`, `free_space_bytes` | facts used by setup and Trash receipts | Keep only what remaining code imports; move into the user module |
| Host-wide probes (docker, simctl, ports inventory) | lived in the removed tracectl scripts | Already deleted with tracectl; skills describe principles instead of tool lists |
| Inventory nudges | review/status told the agent about queued cues, coverage gaps, reconcile hints | Delete with the queues above |
| Classification heuristics (`insights._classify_stop`, `_impact_label`, `trash.is_trace_state` breadth) | code labels what a stop or file was | Delete with insights; keep the narrow `is_trace_state` refusal |
| `host_profiles.py`, `install_manifest.py`, `runtime_env.py`, `mcp_config.py`, `legacy_hooks.py`, `setup.py` | install/uninstall, MCP registration, legacy hook and tracectl/app leftover cleanup | Keep (mechanics) |
| Generated mirrors: `build/plugins` | per-host plugin packages | Keep (generated, gitignored) |
| Generated mirrors: tracked `.agents/skills`, `.agents/plugins/trace` (76 files, two full copies of the runtime) | repo-local copy of the plugin | Delete from git; hosts use the installed plugin |
| Generated rule blocks (`AGENTS.md`, `CLAUDE.md`, `.cursor/rules/trace.mdc`) | project rules from `agent-rules/` | Keep, synced by `scripts/sync_rules.py` |

## MCP surface after the audit

Kept: `trace_setup_project`, `trace_remove_project`, `trace_clear_project_memory`, `trace_get_project_status`,
`trace_get_session_status`, `trace_note_workload` (no `keep`), `trace_finish_session`,
`trace_get_project_preferences`, `trace_update_project_preferences` (no `keep_workload_kind`), `trace_review_project`
(trimmed), `trace_get_project_guidance`, `trace_record_project_guidance`, `trace_record_verified_outcome`.
Added (mechanics): `trace_stop_workload`, `trace_move_to_trash`, and (1.10.0) `trace_record_resource_decision`. `trace_note_workload` also accepts the port a resource listens on instead of its pid. For evals, setting `TRACE_TRASH_ROOT` makes `trace_move_to_trash` move into that folder instead of the macOS Trash. Rescue copies and the Trash/only-copy ledger are retired; existing `trash-ledger.jsonl` files are left as records.
Removed: `trace_record_setup_change`, `trace_get_project_insights`.

## Keep redesign

There is no keep flag. When the agent first meets a resource it decides what should happen to it once the requirement
is finished. It reads per-project memory first; if no entry covers the resource it investigates (what started it,
whether the user asked for it, what depends on it), decides, and records the decision as a guidance item. At task end
it follows the memory. The user corrects behaviour by telling the agent, which revises the entry and records the
user's words as the source. Never assume a keep: only an explicit user ask, or a memory entry the user confirmed,
counts.

**Decisions are required (1.10.0).** The first end-to-end run showed agents never wrote a decision, so the keep

**Saved memory comes back (1.10.2).** `trace_note_workload` and `trace_record_resource_decision` return any saved resource entry that matches the resource: same listening port (the port of the pid or its children), same command (stored only as a hash that ignores numbers and paths), or same kind (not the generic "process"), in `saved_memory` and `detail`, e.g. "Saved memory: user confirmed keep for this resource on <date>; follow it unless the user says otherwise." A decision that contradicts a user-confirmed entry is refused with the reason unless the call carries a new `user:` source, which updates that same entry. A decision that repeats a user-confirmed entry follows it and writes no duplicate. The identity record is `.trace/resource-identities.json`; code still never chooses stop or keep.
redesign never happened in practice. Now every resource noted in a session needs a recorded decision before
`trace_finish_session` will close it; until then the tool refuses and lists the undecided PIDs with what to record.
`trace_record_resource_decision` writes (or revises) a project memory entry `resource:<name>` with the decision,
reason and sources, or links an existing entry by `memory_event_id`, and attaches it to the noted resource. Code
enforces only that a decision exists and that a `keep` is backed by a `user:` source (in the call, or in the reused
entry). Which decision to make stays with the agent.

## What storage cleans – change

Before: every session start and end pruned `.trace/tmp` on its own: it permanently unlinked `hook-worker.log` and
`*.full-pass.json` files older than seven days and truncated the hook log above 256 KB. It also snapshotted cache roots
and tmp scratch for baselines (read-only). After: Trace cleans nothing on its own and reads no cache or tmp roots.
Files leave a project only when the agent moves an approved path to the Trash through `trace_move_to_trash`, after its
safety checks. Old `.trace/tmp` logs and `.trace/state/*.baseline.z` sidecars from earlier versions are left in place;
the agent can retire them like any other file.
