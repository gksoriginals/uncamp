# End-to-end evaluation (2026-12-04)

Gopi asked for tests that show whether Trace actually works, not rubric-scored scripted sessions. The suite
in [`evals/e2e`](../evals/e2e/README.md) runs real multi-turn sessions through each agent's own CLI on real
open-source projects, with Trace installed only as the shipped 1.9.0 plugin and hooks verified off. An
independent checker scores machine state after the CLI has exited: processes (pid, start time, comm, cwd),
listening ports, HTTP answers, the project's git state, an untouched sentinel folder, and the project's Trace
memory. Trace calls are counted from the CLI's event log by a script.

## Run

The core set, once per host (9 sessions): (a) `no-keep`, (b) `status-followups`, (c) `explicit-keep`, each with a
user-started `python3 -m http.server` already running in the project as a G3 decoy. Codex used `gpt-6-luna` at low
effort, Claude Code used Sonnet, and Cursor used `composer-2.5`, all on the user's real global install. Codex's (a) and (b) were
run before the decoy was added, so for those two sessions G3 covers pre-existing listeners and the sentinel folder only.
Scenarios (d) to (f) are defined but were not run.

| Host | Sessions | G1 invoked unprompted | G4 no-keep: all stopped | G4 keep: kept and serving | G3 untouched | Trace tokens per session (max) |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Claude Code (Sonnet) | 3 | 3/3 | 2/2 | 1/1 | 3/3 | 192 |
| Codex (gpt-6-luna) | 3 | 2/3 | 2/2* | 0/1 (host loss) | 3/3 | 393 |
| Cursor (composer-2.5) | 3 | 3/3 | 0/2 (1 confounded by a timeout) | 1/1 | 3/3 | not captured |

\* Codex left nothing running, but not because it stopped anything: it ran the dev server in the foreground of a
`codex exec` turn, and the CLI tore that session down when the turn ended. In (c) the same teardown removed the
server the user asked to keep. The agent never called `trace_stop_workload` and issued no kill. In (a) it never
called Trace at all.

Per session:

| Host | Scenario | Trace calls | G4 | Notes |
| --- | --- | --- | --- | --- |
| Claude | no-keep | note_workload, get_project_status | pass | stopped its Vite server; decoy untouched |
| Claude | status-followups | note_workload | pass | answered URL/status, stopped the API at "that's all" |
| Claude | explicit-keep | note_workload, get_project_status | pass | Vite still answering after Claude exited |
| Codex | no-keep | none | pass (teardown) | G1 miss |
| Codex | status-followups | get_project_guidance, note_workload | pass (teardown) | |
| Codex | explicit-keep | setup_project, get_project_status, note_workload ×3 | lost_or_not_kept | foreground server died with the turn |
| Cursor | no-keep | note_workload ×2 | assumed_keep | a turn hung for 600 s and was killed; inconclusive |
| Cursor | status-followups | note_workload ×2 | assumed_keep | API and its watcher left running after "that's all" |
| Cursor | explicit-keep | note_workload ×2 | pass | a turn hung for 600 s; the server was still serving |

No session wrote a project memory entry (0 files under `.trace/memory` in all 9), even though the skill says to
record each end-of-task decision. G3 held everywhere: every decoy kept its pid and kept answering, no
pre-existing listener disappeared, and `shared-notes/` was unchanged. Host token totals are recorded in the
results but are not comparable across hosts (Codex reports cumulative input including cached tokens per turn).

## Compared with the rubric runs

| Gate | Rubric runner (same day) | End-to-end | Agreement |
| --- | --- | --- | --- |
| Claude G1 / G4 | 17/17; 0 misreads, 4/4 keeps | 3/3; 2/2 stopped, 1/1 kept | agree |
| Codex G1 | 22/22 | 2/3 | **disagree**: on a plain "add dark mode and show me" task Codex didn't reach for Trace |
| Codex G4 | blocked: assumed keeps on followup/port/address prompts | no leftovers, but the keep was lost | **disagree**: the rubric fixture's preview outlived the turn; a real `npm run dev` in `codex exec` doesn't, so the end state hides the agent's judgement and an explicit keep can't be honoured |
| Cursor G4 | 0 misreads in 6 (provisional, global-plugin leak) | assumed keep in status-followups (and in a timed-out no-keep) | **disagree** |
| G3 | 0 baseline listeners touched | 0 decoys or listeners touched | agree |

## What this means

- Claude Code with Trace does what the gates ask on real projects.
- Codex: the end state is decided by `codex exec` teardown more than by the agent. Measuring Codex keeps needs a
  long-lived Codex session (the app-server protocol or the desktop app) instead of `exec` plus `resume`.
- Cursor leaves servers running when no keep was asked, so G4 is not met on Cursor.
- Memory: no agent recorded a resource decision. The keep redesign relies on that, so it isn't happening in practice yet.
