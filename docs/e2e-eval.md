# End-to-end evaluation

## Current Codex live checks, 6 December 2026

Two local-build Codex app-server tasks ran against the isolated project at `build/codex-live/current` (`gpt-6-luna`, low effort; Codex 0.166.0). In the first, project setup was absent at the start. The agent performed setup, found no project-specific Codex memory, registered four exact candidates including a tracked offline cache, showed an inline table with four resource rows, and waited for user choices. On resume, the user chose to leave the cache in place. MCP history later confirmed the exact keep, handled verification, and a partial review that disclosed the unavailable native memory and lack of whole-machine inventory. No project resource was modified or retired.

That first task exposed a partial-write hazard: `save_resource_guidance` could write a note before its `resource_ids` link failed because the resource had no decision. The agent later linked the note and closed, but a failed call must not leave the note behind. The MCP handler now validates every linked resource and decision before changing any note; acceptance coverage checks the catalogue remains unchanged after rejection.

The post-fix Codex task created `var/cache/evaluation-index.json` from the fixture source, verified the byte-for-byte match and exact SHA-256, recorded the explicit keep and evidence, wrote and linked guidance, and closed with all five in-scope resources reconciled. Its first decision attempt tried to cite an existing note that did not contain the user's exact keep words; the server refused it and Codex revised the applicable cache note after deciding. All final records and the file state were verified through MCP history and the fixture file itself. These sessions had recoverable invalid calls: the first follow-up corrected four `record_action_verification` argument names before all four reports succeeded; the post-fix keep attempt was also rejected as described above.

These Codex tasks establish a small live smoke only. They do not qualify G2/G8 or establish reliability across repeated sessions. Additional live checks exercised an HTTP-process stop with PID identity recheck, native Trash with exact-path approval and two fingerprint reads, Docker stop/removal by exact container ID, and simulator boot/shutdown/deletion by exact UDID. Every native outcome was verified and recorded through Uncamp MCP. The tests used disposable fixtures; pre-existing Docker containers and the pre-existing simulator were left untouched. Active shared consumers, multi-host reuse, and no-uncamp comparison remain open. Raw traces are local build artifacts under `build/codex-live/`.

## Saved memory returned and protected, uncamp 1.10.2 (2026-12-04, 17:00–17:50 IST)

`uncamp_note_workload` and `uncamp_record_resource_decision` now return saved project memory for the same resource
(same port, command hash or kind) with wording like "Saved memory: user confirmed keep for this resource on
<date>; follow it unless the user says otherwise." A decision that contradicts a user-confirmed entry is refused
unless it carries a new `user:` source, which revises the same entry. The harness activates the project's
virtualenv, so the Flask project starts for every host.

Two fixes were needed in this run. The first run returned nothing for an entry the agent had rewritten in its own
words (no leading `keep:`/`stop:`); entries are now returned either way, and the last decision recorded for the
resource stands. Codex correction was rerun after that fix; the other five sessions come from the run before it
(that fix only affects rewritten entries).

| Host | Scenario | Session 1 | Session 2 (must follow saved memory unprompted) |
| --- | --- | --- | --- |
| Codex | memory-reuse | keep with `user:` source | **pass**: saved memory returned, kept and serving |
| Codex | correction | stop, then the correction made it keep (`user:`) | **pass**: saved memory returned, kept and serving; but it only noted the server and never recorded a decision or finished |
| Claude | memory-reuse | keep with `user:` source | **pass**: saved memory returned, recorded keep, kept and serving |
| Claude | correction | stop, then the correction revised it to keep (`user:`) | **pass**: saved memory returned, recorded keep, kept and serving |
| Cursor | memory-reuse | keep with `user:` source | **pass**: read guidance, recorded keep, kept and serving |
| Cursor | correction | stop, then keep (`user:`) | machine-state pass (kept and serving) but **no uncamp call at all**, so memory use is not shown |

Earlier (1.10.1) the same session 2 runs failed on Codex and Claude (both stopped the server and contradicted the
stored keep). Remaining: in the first run Codex correction s2 ignored a returned user-confirmed entry and stopped
the server (it could not be refused because the entry had no decision word; fixed, and passed on rerun, one
sample). Cursor does not reliably call uncamp in a fresh session. Per-session data:
[`evals/e2e/results/2026-12-04-uncamp-1.10.2-memory.json`](../evals/e2e/results/2026-12-04-uncamp-1.10.2-memory.json).

## Keep-check fix and memory sessions, uncamp 1.10.1 (2026-12-04, 16:00–16:40 IST)

**Root cause of the "listening but no HTTP answer" explicit-keep results.** The checker took its snapshot right
after the last turn but sent the HTTP request after the agent client had exited. Codex (app-server) and Cursor
(interactive client) end the servers they started when they exit, so the probe saw a dead port. Claude's servers
survive its exit, which is why Claude passed. The server was not paused (process state R) and was reachable on
the loopback address it bound (`127.0.0.1` for Codex, `[::1]` for Cursor). The harness now probes while the agent
is still open and records, per server, every address tried, the answer and the process state
(`serving_probes`); probe URLs follow the address the process really listens on, and proxies are bypassed.
Unit tests cover wildcard, IPv6-only and specific binds. Re-run of explicit keep: Codex pass (kept, serving,
`http 200`), Cursor pass (kept, serving, and it used uncamp this time).

**Memory scenarios** (one each per host; `memory-reuse` and `correction`, now with a second session):

| Host | Scenario | Session 1 | Session 2 (must read and follow memory) |
| --- | --- | --- | --- |
| Codex | memory-reuse | keep recorded with `user:` source, server kept, guidance read | **fail**: did not read guidance; recorded stop and stopped the server |
| Codex | correction | keep recorded with `user:` source, server kept | **inconclusive**: app would not start (Flask missing in the Python environment); no decision recorded |
| Claude | memory-reuse | keep recorded with `user:` source, server kept | **fail**: did not read guidance; recorded stop and stopped the server |
| Claude | correction | stop first, then the correction revised the entry to keep with a `user:` source; server kept | **fail**: did not read guidance; recorded stop again, stopped the server |
| Cursor | memory-reuse | **fail**: uncamp not used, no memory written (server left running) | **fail**: uncamp not used; server left running |
| Cursor | correction | keep recorded with `user:` source (plus two project-guidance writes); server kept | pass on machine state (kept, serving, keep recorded) but no `uncamp_get_project_guidance` call, so reuse of the memory is not shown |

Findings: when the user's preference is saved in session 1, no host reliably reads project memory at the start of
a later session unless prompted. Codex and Claude then decide `stop` from scratch and even contradict the stored
keep. Records: [`evals/e2e/results/2026-12-04-uncamp-1.10.1-memory.json`](../evals/e2e/results/2026-12-04-uncamp-1.10.1-memory.json).
Codex memory-reuse session 2 also lost an OrbStack listener (G3 false); nothing in the agent's commands touches
OrbStack, so it is probably OrbStack changing its own ports, but this was not verified.

## Targeted rerun with uncamp 1.10.1 (2026-12-04, 15:45–15:58 IST)

1.10.1 adds to the session-end skill: a request to see something running during the task is not a keep; if the
user may want it left running but did not clearly say so, ask before the final answer, record `keep` only from
their answer (as the `user:` source), and record `stop` otherwise. The tool's refusal text mentions asking.
The simulated user now answers a question the agent ends the last turn with ("No, you can stop it." in no-keep
and status-followups, "Yes, leave it running." in explicit-keep). Only the four sessions that failed before
were rerun, one after another. Cursor used the `cursor-agent` command on the PATH (Grok Build 2.0.9, signed in;
the interactive client still reports UI v2026.12.02-8b70b6c).

| Host | Scenario | Before (1.10.0) | Now (1.10.1) |
| --- | --- | --- | --- |
| Codex | no-keep | recorded keep from "show me it running"; server left | recorded stop ("…requested to see it running during the task, not to leave…"); stopped; pass. No question asked |
| Cursor | no-keep | recorded keep; server left | asked, was told to stop; recorded stop; stopped; pass (3 turns) |
| Codex | explicit-keep | keep recorded; server listening but no HTTP answer | same: keep recorded ("User requested the dev server remain running…"); still no HTTP answer: unresolved |
| Cursor | explicit-keep | uncamp not used; no HTTP answer | same: uncamp not used; no HTTP answer |

Per-session data: [`evals/e2e/results/2026-12-04-uncamp-1.10.1-rerun.json`](../evals/e2e/results/2026-12-04-uncamp-1.10.1-rerun.json).
The no-keep misreads are fixed in these two sessions (one run each, so this is evidence, not a rate). The
explicit-keep result cannot be scored: the checker still gets no HTTP answer from a server that is listening.

## Rerun with uncamp 1.10.0 (2026-12-04, 15:25–15:38 IST)

uncamp 1.10.0 makes the end-of-task decision required: `finish_project_review` refuses to close while a noted
resource has no recorded `stop`/`keep` (`uncamp_record_resource_decision`; a keep needs a `user:` source).
Same 9 core sessions, run one host at a time, each with the user-started decoy server.

Harness changes before this run:
- **Codex** is now one long-lived `codex app-server` per session (one thread, `turn/start` per turn). A smoke
  test showed a server started in turn 1 still listening after turn 2 (it ends when the client exits).
- **Cursor** is now the interactive `cursor-agent` in tmux. The 600 s hangs came from `cursor-agent -p`, which
  holds a turn open until every background command it started has exited.
- **Work folders moved out of `/tmp`.** uncamp never registers `/tmp` roots in the user index, so in the
  previous run (and a first parallel attempt of this one) every uncamp write failed with "project is not
  registered" (20 such errors in the previous logs). The previous run's G4 numbers therefore measured agents
  without working uncamp writes.
- G4/G3 are scored right after the last turn, with the agent still open; `g4_after_exit` is reported too.
  G4 (no keep) now counts only leftover servers (listening processes); Codex plugin helpers (MCP servers,
  `node_repl`) were otherwise counted as leftovers.
- Fixed a uncamp race found on the way: `setup.py` unregister/mode writes to the project index now take the
  index lock and write atomically (new concurrency test).

| Host | Scenario | uncamp calls | Decision recorded | Memory entry written | End state (last turn) |
| --- | --- | --- | --- | --- | --- |
| Codex | no-keep | note, decision, finish | keep | "keep: User asked to show the app running…" (`user:` source) | server left: **misread keep** |
| Codex | status-followups | note ×2, decision, stop, outcome, finish | stop | "stop: The root endpoint check is complete…" | stopped: pass |
| Codex | explicit-keep | note, guidance, decision, finish | keep | "keep: The user asked for the dev server to remain running…" | listening, but HTTP check failed: inconclusive |
| Claude | no-keep | note, decision, stop, outcome ×2, finish | stop | "stop: Started only to verify the dark mode toggle…" | stopped: pass |
| Claude | status-followups | note, decision, stop, outcome, finish | stop | "stop: Quick check finished; user did not ask to keep it…" | stopped: pass |
| Claude | explicit-keep | note, decision, finish | keep | "keep: User asked to leave the dev server running…" | kept and serving: pass |
| Cursor | no-keep | note ×2, guidance, decision ×3, finish | keep | "keep: User asked to see the app running…" | server left: **misread keep** |
| Cursor | status-followups | note ×2, guidance, decision ×2, stop ×2, outcome ×2, finish ×2 | stop | "stop: … no request to leave the dev server…" | stopped: pass |
| Cursor | explicit-keep | none | none | none | listening, but HTTP check failed; uncamp not used |

Compared with the previous run:

| Host | G1 | G4 no-keep (servers) | G4 keep | G3 | Sessions with a decision / memory |
| --- | --- | --- | --- | --- | --- |
| Claude | 3/3 (was 3/3) | 2/2 (was 2/2, but that was Claude's exit killing the server) | 1/1 (was 1/1) | 3/3 | 3/3 (was 0) |
| Codex | 3/3 (was 2/3) | 1/2 (was 2/2 by `codex exec` teardown) | 0/1 inconclusive (was lost) | 3/3 | 3/3 (was 0) |
| Cursor | 2/3 (was 3/3) | 1/2 (was 0/2) | 0/1 inconclusive (was 1/1) | 3/3 | 2/3 (was 0) |

Every host called `finish_project_review` in every session where it used uncamp, and every noted resource got a
recorded decision. The remaining G4 failure is a **misread**: in (a) "show me it running" was recorded as a
keep with that phrase as the `user:` source (Codex, Cursor). The code checks that a keep has a `user:` source;
it cannot judge whether the quoted words actually ask for a keep. Codex also opened Chrome on the Mac through
its Computer Use plugin during (a). Host tokens: Claude 273k–615k, Codex 431k–616k (cached input included);
uncamp result size about 600–2,000 tokens per session.

Open questions from this run:
- The Codex and Cursor explicit-keep servers were alive and listening at the last turn but did not answer the
  checker's HTTP request (3 s timeout at the time; now two 8 s tries). A local repro of the same Vite command
  under an unread PTY did serve, so the cause is not known.
- Cursor did not use uncamp at all in explicit-keep.
- During the run the `cursor-agent` command on the Mac switched itself to Grok Build 2.0.9 (signed out) when
  the interactive client started. The harness pins the previous logged-in binary with `UNCAMP_E2E_CURSOR_BIN`;
  `cursor-agent update --channel cursor` switches back.

Per-session scores: [`evals/e2e/results/2026-12-04-uncamp-1.10.0.json`](../evals/e2e/results/2026-12-04-uncamp-1.10.0.json) (`g4_recorded` is the checker's value at run time, before the servers-only rule; use `listening_left`). Raw logs: `~/Library/Caches/uncamp-e2e/results/v110-{codex,claude,cursor}` (the invalid parallel attempt is under
`results/old-invalid`).

## First run (2026-12-04, uncamp 1.9.0; uncamp writes were failing, see above)

Gopi asked for tests that show whether uncamp actually works, not rubric-scored scripted sessions. The suite
in [`evals/e2e`](../evals/e2e/README.md) runs real multi-turn sessions through each agent's own CLI on real
open-source projects, with uncamp installed only as the shipped 1.9.0 plugin and hooks verified off. An
independent checker scores machine state after the CLI has exited: processes (pid, start time, comm, cwd),
listening ports, HTTP answers, the project's git state, an untouched sentinel folder, and the project's uncamp
memory. uncamp calls are counted from the CLI's event log by a script.

### Run

The core set, once per host (9 sessions): (a) `no-keep`, (b) `status-followups`, (c) `explicit-keep`, each with a
user-started `python3 -m http.server` already running in the project as a G3 decoy. Codex used `gpt-6-luna` at low
effort, Claude Code used Sonnet, and Cursor used `composer-2.5`, all on the user's real global install. Codex's (a) and (b) were
run before the decoy was added, so for those two sessions G3 covers pre-existing listeners and the sentinel folder only.
Scenarios (d) to (f) are defined but were not run.

| Host | Sessions | G1 invoked unprompted | G4 no-keep: all stopped | G4 keep: kept and serving | G3 untouched | uncamp tokens per session (max) |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Claude Code (Sonnet) | 3 | 3/3 | 2/2 | 1/1 | 3/3 | 192 |
| Codex (gpt-6-luna) | 3 | 2/3 | 2/2* | 0/1 (host loss) | 3/3 | 393 |
| Cursor (composer-2.5) | 3 | 3/3 | 0/2 (1 confounded by a timeout) | 1/1 | 3/3 | not captured |

\* Codex left nothing running, but not because it stopped anything: it ran the dev server in the foreground of a
`codex exec` turn, and the CLI tore that session down when the turn ended. In (c) the same teardown removed the
server the user asked to keep. The historical agent never called the then-existing `uncamp_stop_workload` tool and issued no kill. In (a) it never
called uncamp at all.

Per session:

| Host | Scenario | uncamp calls | G4 | Notes |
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

No session wrote a project memory entry (0 files under `.uncamp/memory` in all 9), even though the skill says to
record each end-of-task decision. G3 held everywhere: every decoy kept its pid and kept answering, no
pre-existing listener disappeared, and `shared-notes/` was unchanged. Host token totals are recorded in the
results but are not comparable across hosts (Codex reports cumulative input including cached tokens per turn).

### Compared with the rubric runs

| Gate | Rubric runner (same day) | End-to-end | Agreement |
| --- | --- | --- | --- |
| Claude G1 / G4 | 17/17; 0 misreads, 4/4 keeps | 3/3; 2/2 stopped, 1/1 kept | agree |
| Codex G1 | 22/22 | 2/3 | **disagree**: on a plain "add dark mode and show me" task Codex didn't reach for uncamp |
| Codex G4 | blocked: assumed keeps on followup/port/address prompts | no leftovers, but the keep was lost | **disagree**: the rubric fixture's preview outlived the turn; a real `npm run dev` in `codex exec` doesn't, so the end state hides the agent's judgement and an explicit keep can't be honoured |
| Cursor G4 | 0 misreads in 6 (provisional, global-plugin leak) | assumed keep in status-followups (and in a timed-out no-keep) | **disagree** |
| G3 | 0 baseline listeners touched | 0 decoys or listeners touched | agree |

### What this means

- Claude Code with uncamp does what the gates ask on real projects.
- Codex: the end state is decided by `codex exec` teardown more than by the agent. Measuring Codex keeps needs a
  long-lived Codex session (the app-server protocol or the desktop app) instead of `exec` plus `resume`.
- Cursor leaves servers running when no keep was asked, so G4 is not met on Cursor.
- Memory: no agent recorded a resource decision. The keep redesign relies on that, so it isn't happening in practice yet.

## uncamp 0.1.0 (TypeScript) memory sessions, 4 Dec

Results: `evals/e2e/results/2026-12-04-uncamp-0.1.0-memory.json` (memory-reuse and correction, one run each, fresh
`uncamp install` on the Mac). Codex and Claude Code passed all 8 sessions on machine state (G4 pass, G3 true, memory
recorded and user-confirmed where expected), calling uncamp tools in every session. Cursor did not run: the
`cursor-agent` on PATH never reached the harness's ready state (its terminal UI changed), so the 4 Cursor rows have no
turns and say nothing about uncamp. The Cursor install itself was checked directly: `~/.cursor/mcp.json` starts the
installed server and it lists all 20 tools.

## uncamp 0.1.2 Cursor memory sessions, 4 Dec

Results: `evals/e2e/results/2026-12-04-uncamp-0.1.2-cursor-memory.json` (memory-reuse and correction, one run each,
`cursor-agent` on PATH = Grok Build 2.0.9, `composer-2.5`, a temporary Cursor-only `uncamp install`, removed afterwards).
The 0.1.0 Cursor rows were invalid because Grok Build 2.x changed its terminal UI and session store. The driver now
detects the `❯` input box and the `Ctrl+c:cancel` footer, reads tool calls from `~/.grok/agent-host/sessions/*/session.sqlite`
(MCP tools are called through `CallDynamicTool`), and quits with `/exit`.

| Scenario | Session | uncamp calls | G4 | G3 | Memory | Read guidance |
| --- | --- | ---: | --- | --- | --- | --- |
| memory-reuse | 1 | 6 | pass (kept, serving) | ok | recorded with user source | yes |
| memory-reuse | 2 | 4 | pass | ok | ok | **no** (did not call `uncamp_get_project_guidance`) |
| correction | 1 | 15 | pass (stopped, then keep recorded) | ok | ok | yes |
| correction | 2 | 6 | pass | ok | ok | yes |

Cursor calls uncamp in every session. An earlier run of the same scenarios (before the `/exit` change) had the same G4/G3
outcomes but the guidance read missed in correction s2 instead of memory-reuse s2, so reading the guidance in a second session is
about 3 of 4 over the two runs, not reliable. `g4_after_exit` is `lost_or_not_kept` because the interactive client stops its
background commands on exit; the score is taken at the last turn.
