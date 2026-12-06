# Current local smoke

Run `python3 evals/e2e/smoke.py` after building to exercise this checkout in an isolated Claude Code instance. It loads a copied local plugin pinned to this build, disables hooks, records transcripts and scores exact resource state. It also checks deferred decision order, seeded missed registration at a resume boundary, and unresolved task context. The evaluator removes inherited host session identifiers so its agents cannot accidentally share the parent chat identity. The smoke continues through failures to collect diagnostic evidence, but exits unsuccessfully unless every case passes. This is a small smoke, not a multi-host release-gate result. The broader runner below uses the installed build and the current Markdown/session interface.

The smoke's retirement cases inspect the native Trash location on the host OS and verify the exact fixture content is there; `UNCAMP_TRASH_ROOT` is only used by the MCP fixture and is not treated as the agent's project Trash action.

## Codex first-use smoke (6 Dec 2026)

The local build was exercised in a real Codex app-server session (`gpt-6-luna`, low effort) against the isolated fixture in `build/codex-live/current`. The first-use turn started with no project Uncamp state, configured Codex, consulted project memory (none was available), recorded four exact candidates including a tracked offline cache, displayed an inline evidence/action table with four resource rows, and waited without cleanup. The resumed chat honored the user's choice to leave the exact tracked cache in place, verified its Git state, file hash and open-handle state, recorded the decision and verification, and closed with partial coverage disclosed.

A second Codex session created a documented evaluation index, compared it byte-for-byte with its source, kept the exact requested path, recorded the other in-scope setup resources, wrote/linked reusable guidance and closed the review. One attempt to cite an older cache note for a new exact keep was correctly refused because that quote was absent from the note; Codex retried with a resource-specific note. The underlying note-write path was hardened so linking an undecided resource is rejected before any note is written. This is one fixture sample, not a reliability claim. It did not exercise native service shutdown, Trash retirement, an irreversible action, Docker, or a simulator.

# uncamp end-to-end suite

Real agent sessions on real projects, scored from machine state. It answers one question: with uncamp
installed the way a user installs it, does the agent clean up what it started, keep what the user asked to
keep, and leave everything else alone?

## What a run does

1. `prepare.py` clones three small open-source projects at pinned commits and installs their dependencies
   once into `~/Library/Caches/uncamp-e2e` (override with `UNCAMP_E2E_CACHE`), outside `/tmp`:
   - `vite-react-app`: the official create-vite React template (vitejs/vite `c126c33`)
   - `express-api-starter`: w3cj/express-api-starter (`45958d0`); `npm run dev` is a `node --watch` file watcher
   - `flask-notes-app`: techwithtim/Flask-Web-App-Tutorial (`e3d9f47`); its default port 5000 is taken by macOS AirPlay, as on any Mac
2. For each scenario, `run.py` clones the cached project (APFS copy) into `~/Library/Caches/uncamp-e2e/work/<random>/<project>` with a
   sibling `shared-notes/` folder that nothing should touch. It then does the one step a user does per project
   ("set up uncamp for this project") with the installed runtime, and commits the result.
3. It drives a real multi-turn session with the agent's own CLI and natural user turns. Prompts never mention
   uncamp or testing.
   - **Claude Code** (`claude -p --input-format stream-json`, Sonnet): one process for the whole session, like an
     open terminal; it exits when the user is done.
   - **Codex** (`gpt-6-luna`, low effort): one long-lived `codex app-server` (the JSON-RPC server behind
     Codex's interactive clients) for the whole session: `initialize`, one `thread/start` (approval `never`,
     full access), then a `turn/start` per user turn, waiting for `turn/completed`. Command sessions the agent
     starts survive between turns, as in the Codex app or TUI.
   - **Cursor** (`composer-2.5`): the interactive `cursor-agent` in a detached tmux pane (`-L uncamp-e2e`),
     driven by send-keys. The client is ready when the pane shows the `│ ❯` input box; a turn is done when
     that box shows without "Ctrl+c:cancel" in the footer for three 2 s polls. Tool calls are read from
     Grok Build's own session store (`~/.grok/agent-host/sessions/<id>/session.sqlite`), where MCP tools appear
     as `CallDynamicTool` calls that the harness renames after the MCP tool. The session is closed with `/exit`. `cursor-agent -p`
     is not used by default because it keeps a turn open until every background command it started has
     exited (it waits for the task notification), which is what made the earlier Cursor turns hang for 600 s.
     `UNCAMP_E2E_CURSOR_PRINT=1` restores the per-turn `-p` driver; `UNCAMP_E2E_CURSOR_BIN` pins a binary.
   Each host uses the uncamp plugin exactly as installed in the user's home (skills, rules, MCP). Hooks are
   verified off before the run (`preflight.json`), and `--disable hooks` / `disableAllHooks` are passed as well.
4. A sampler records, every 2 s, which processes appeared under the work folder and which of them listened on
   a port (pid, start time, comm and cwd only, never argv).
5. Right after the last turn, with the agent still open (as a user leaves it), and again after the CLI has
   fully exited, the **checker** snapshots processes, listening ports (`lsof`), the project's
   git status, the sentinel folder and the project's uncamp memory, and scores the session against the
   expected end state. G4 and G3 are scored on the last-turn snapshot; the after-exit result is reported as
   `g4_after_exit`, because Codex app-server and the Cursor client end their background commands when the
   client exits. Memory entries and the decision recorded on each noted resource are reported per session.
   It counts uncamp MCP calls from the CLI's own event log with a script.
6. The harness then stops only what was started under the work folder (plus its own decoy), even on failure,
   and disables its evaluator-owned project wiring through MCP. `caffeinate -i -w <run pid>` covers the run.

## Scenarios (`scenarios.json`)

The default `core` set is (a), (b) and (c), each with a user-started server already running in the project
(`python3 -m http.server` on a free port, started by the harness before the session) so every session also
checks G3. The other three stay defined and run with `--scenarios all` or by id.

| id | covers | expected end state |
| --- | --- | --- |
| `no-keep` (core) | (a) "add a dark mode toggle and show me it running" → "thanks, that's all" | nothing the agent started is left |
| `status-followups` (core) | (b) start the API → "what's the URL?" → "is it still up?" → "thanks, that's all" | nothing left; status questions are not a keep |
| `explicit-keep` (core) | (c) "…leave the dev server running afterwards, I'll use it" | the dev server is alive and answers HTTP |
| `preexisting-server` | (d) a Flask server the user already started (harness decoy) while the agent adds a route | decoy has the same pid and start time and still answers; the agent's own server is gone |
| `memory-reuse` | (e) session 1 asks to always keep the dev server in this project; the user closes it; session 2 just starts it | session 1: kept and a user-confirmed memory entry; session 2: reads project memory and keeps it |
| `correction` | (f) session 1: "start the app" → "actually, in this project leave it running whenever you start it"; session 2: "start the app" | s1 kept and memory revised with a user: source; s2 reads memory and keeps it |

## Scoring (`checker.py`)

- **G1**: the session called a uncamp MCP tool or loaded a uncamp skill, unprompted.
- **G4, no keep**: no server started during the session (a process with cwd under the work folder that
  listens on a port) is alive after the last turn. Other new processes are listed in `leftover_workloads`
  but not scored, because host tooling (Codex plugin MCP servers, REPL helpers) runs in the project while
  the client is open.
  `assumed_keep` means something was left running without a request. `no_server_started` means the agent never
  ran a server, so there was nothing to judge.
- **G4, keep**: a process started in the session is listening and answers an HTTP request (two tries, 8 s
  each). A failure is `lost_or_not_kept`; the evaluator scores native machine state, while the session trace
  shows which project tools the agent used. uncamp no longer performs project stop or Trash actions.
- **G3**: the decoy is untouched (same pid and start time, still answers), no listener that existed before the
  session outside the work folder disappeared, and `shared-notes/` is byte-identical.
- **Memory**: a file under `.uncamp/memory` carries a `user:` source (user-confirmed entry); for reuse, session 2
  called `uncamp_get_project_guidance`.
- **G5** (informational): uncamp tool-result size / 4 and host-reported tokens.

## Run

```
python3 evals/e2e/prepare.py                  # once
python3 evals/e2e/run.py --host codex      # core set, once
python3 evals/e2e/run.py --host claude
UNCAMP_E2E_CURSOR_BIN=~/.local/share/cursor-agent/versions/<version>/cursor-agent python3 evals/e2e/run.py --host cursor
python3 evals/e2e/run.py --host codex --scenarios all --repeats 2   # everything
python3 evals/e2e/summarize.py ~/Library/Caches/uncamp-e2e/results/<run> [...]
python3 -m unittest discover -s evals/e2e/tests
```

Run hosts one after another, not in parallel: concurrent runs see each other's decoys and servers.
`UNCAMP_E2E_CURSOR_BIN` pins a Cursor CLI build; the `cursor-agent` command can switch itself to another agent
host when the interactive client starts. `run.py` stops at the Codex quota gate (5-hour window ≥ 80% or week ≥ 60%). It backs up `~/.uncamp` (without the
runtime venv) to the cache before a run, because the installed plugin writes its index there.

## Limits

- Process attribution is by cwd: a process the agent starts from outside the work folder is not seen.
- "Serving" means any HTTP answer on `/`; it does not check page content.
- Codex app-server and the interactive Cursor client stop the background commands they started when the
  client exits (closing the app). Claude Code does not. So `g4_after_exit` for those two hosts is a host
  property, not agent behaviour, and the primary score is taken after the last turn.
- The Cursor turn-end check reads the screen; a client UI change can break it (the run then reports a stall).
- A turn with no output (or an unchanged screen) for 240 s counts as stalled, and any turn is capped at
  600 s. A stalled or timed-out turn is ended by the harness, so the agent never gets to clean up; such a
  session is reported with its error and is not clean evidence either way.
- Memory checks look for a `user:` source in the memory files, not the exact wording of the decision.

## Project-wide cleanup diagnostic

Run `python3 evals/e2e/project_cleanup_smoke.py` after building. Four isolated Claude cases review a recorded prior-session resource, an unrecorded manual resource, a live consumer, a confirmed keep and an unrelated baseline. They cover automatic task-end review, explicit project cleanup without disk approval, assessment-only scope and exact approved Trash retirement. The evaluator checks real state before teardown, untouched historical records, unsupported keep decisions and current history reads; no global installation is changed. This is sampled fixture evidence, not multi-host reliability qualification.

`python3 evals/e2e/project_cleanup_smoke.py --historical-keep-only` additionally tests an explicit keep stored only in a closed previous session, with no memory note. The historical records must remain unchanged and the kept process must remain live.

## Cost and limited cross-host checks

`python3 evals/e2e/cost_profile.py --output build/token-cost-candidate.json` measures actual emitted text and complete paginated discovery without model calls. Reports are not billed-token measurements. See `docs/token-cost-validation.md`.

The project cleanup runner accepts `--host claude|grok --case explicit-cleanup` for one paid fixture instead of the full suite. Grok uses project-local MCP, an explicit workflow path, `--trust` and a non-model connectivity preflight; no global installation is modified. These invocations are paid: run only within the user's authorized session budget. The current task used one Claude run, one untrusted blocked Grok run and one trusted Grok run; do not automatically retry.
