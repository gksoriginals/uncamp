# Abstraction audit

uncamp is a plugin for coding-agent harnesses: skills, one agent rule, a small MCP server, and the harness's own UI.
The coding agent makes the decisions; uncamp's code only does mechanics the agent cannot do safely or consistently
by itself. This audit lists the current TypeScript runtime modules and the verdict for each. Completed deletions
from the pre-TypeScript (app, hooks, tracectl) era are summarised at the end, not listed module by module.

Rule used for every verdict:

- **Keep (mechanics)**: stopping a process cleanly, moving files to the Trash with safety checks, reading and writing
  project memory, install/setup plumbing.
- **Replace**: the decision moves into skill guidance plus per-project memory written by the agent.
- **Delete**: no remaining caller, hook-era or app-era only, or a measurement nobody decides on.

## Modules

| Module / decision | What it does today | Verdict |
| --- | --- | --- |
| `src/mcp/server.ts` | stdio MCP adapter, 20 `uncamp_*` tools | Keep |
| `src/memory.ts`, `src/guidance.ts` | memory events, Item/Actions, guidance read/write, verified outcomes, the four memory tools | Keep (memory mechanics) |
| `src/core.ts` | atomic writes, locks, frontmatter, redaction, record validation (including `resource_observation` events still accepted in memory) | Keep (mechanics) |
| `src/projectRoot.ts` | project root resolution, registration, configured/opt-out checks | Keep (mechanics) |
| `src/approvals.ts` | exact path + fingerprint approvals from memory | Keep (safety mechanic used by Trash moves) |
| `src/trash.ts` | safe move to macOS Trash after never-delete, git, fingerprint and uncamp-state checks | Keep; exposed as `uncamp_move_to_trash` |
| `src/workloads.ts` | process facts, identity check, TERM→wait→KILL of a noted process group | Keep; exposed as `uncamp_stop_workload`. Code does not decide which processes to stop. |
| `src/preferences.ts` | host enable and item suppressions | Keep (user-set config). Kind-based keeps were removed. |
| `src/session.ts` | session record and noted workloads; finish refuses until every noted resource has a recorded decision | Keep. Code enforces that a decision exists and that a keep has a `user:` source; it does not choose the decision. |
| `src/cli.ts`, `src/cliArgs.ts` | `uncamp` CLI: install, uninstall, project register/setup/remove, and `mcp` | Keep (plumbing) |
| `src/setup.ts`, `src/install/` | install/uninstall, local marketplace, host plugin registration, rule blocks, Cursor skill copies | Keep (plumbing) |
| `src/scripts/sync.ts` | generates plugin manifests, MCP config, the Cursor rule, marketplaces and repo rule blocks; validates `plugin/skills/` | Keep (plumbing) |
| Generated rule blocks (`AGENTS.md`, `CLAUDE.md`, `.cursor/rules/uncamp.mdc`) and plugin manifests | synced from `rules/project-rule.md` and `package.json` | Keep, synced by `node dist/scripts/sync.js` |
| Skills (`plugin/skills/`) | when to use uncamp and how to reason | Keep; edited in place, validated (not generated) by sync `--check` |

Already deleted (app, hooks, tracectl, Python runtime): Insights, coverage ledger, setup-change queues, host-wide probes, session baselines and health scores, token accounting in the runtime, kind-based keeps, hook-era tmp pruning, rescue copies, and the `trace_runtime` / uv venv install path. `evals/reference/reference_runtime` is a frozen copy of some of that Python for historical eval fixtures only.

## MCP surface after the audit

Kept: `uncamp_setup_project`, `uncamp_remove_project`, `uncamp_clear_project_memory`, `uncamp_get_project_status`,
`uncamp_get_session_status`, `uncamp_note_workload` (no `keep`), `uncamp_finish_session`,
`uncamp_get_project_preferences`, `uncamp_update_project_preferences` (no `keep_workload_kind`), `uncamp_review_project`
(trimmed), `uncamp_get_project_guidance`, `uncamp_record_project_guidance`, `uncamp_record_verified_outcome`.
Added (mechanics): `uncamp_stop_workload`, `uncamp_move_to_trash`, and (1.10.0) `uncamp_record_resource_decision`. `uncamp_note_workload` also accepts the port a resource listens on instead of its pid. For evals, setting `UNCAMP_TRASH_ROOT` makes `uncamp_move_to_trash` move into that folder instead of the macOS Trash. Rescue copies and the Trash/only-copy ledger are retired; existing `trash-ledger.jsonl` files are left as records.
Removed: `uncamp_record_setup_change`, `uncamp_get_project_insights`.

## Keep redesign

There is no keep flag. When the agent first meets a resource it decides what should happen to it once the requirement
is finished. It reads per-project memory first; if no entry covers the resource it investigates (what started it,
whether the user asked for it, what depends on it), decides, and records the decision as a guidance item. At task end
it follows the memory. The user corrects behaviour by telling the agent, which revises the entry and records the
user's words as the source. Never assume a keep: only an explicit user ask, or a memory entry the user confirmed,
counts.

**Decisions are required (1.10.0).** The first end-to-end run showed agents never wrote a decision, so the keep

**Saved memory comes back (1.10.2).** `uncamp_note_workload` and `uncamp_record_resource_decision` return any saved resource entry that matches the resource: same listening port (the port of the pid or its children), same command (stored only as a hash that ignores numbers and paths), or same kind (not the generic "process"), in `saved_memory` and `detail`, e.g. "Saved memory: user confirmed keep for this resource on <date>; follow it unless the user says otherwise." A decision that contradicts a user-confirmed entry is refused with the reason unless the call carries a new `user:` source, which updates that same entry. A decision that repeats a user-confirmed entry follows it and writes no duplicate. The identity record is `.uncamp/resource-identities.json`; code still never chooses stop or keep.
redesign never happened in practice. Now every resource noted in a session needs a recorded decision before
`uncamp_finish_session` will close it; until then the tool refuses and lists the undecided PIDs with what to record.
`uncamp_record_resource_decision` writes (or revises) a project memory entry `resource:<name>` with the decision,
reason and sources, or links an existing entry by `memory_event_id`, and attaches it to the noted resource. Code
enforces only that a decision exists and that a `keep` is backed by a `user:` source (in the call, or in the reused
entry). Which decision to make stays with the agent.

## What storage cleans – change

Before: every session start and end pruned `.uncamp/tmp` on its own: it permanently unlinked `hook-worker.log` and
`*.full-pass.json` files older than seven days and truncated the hook log above 256 KB. It also snapshotted cache roots
and tmp scratch for baselines (read-only). After: uncamp cleans nothing on its own and reads no cache or tmp roots.
Files leave a project only when the agent moves an approved path to the Trash through `uncamp_move_to_trash`, after its
safety checks. Old `.uncamp/tmp` logs and `.uncamp/state/*.baseline.z` sidecars from earlier versions are left in place;
the agent can retire them like any other file.
