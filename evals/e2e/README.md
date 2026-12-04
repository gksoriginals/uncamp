# Trace end-to-end suite

Real agent sessions on real projects, scored from machine state. It answers one question: with Trace
installed the way a user installs it, does the agent clean up what it started, keep what the user asked to
keep, and leave everything else alone?

## What a run does

1. `prepare.py` clones three small open-source projects at pinned commits and installs their dependencies
   once into `~/Library/Caches/trace-e2e` (override with `TRACE_E2E_CACHE`), outside `/tmp`:
   - `vite-react-app`: the official create-vite React template (vitejs/vite `c126c33`)
   - `express-api-starter`: w3cj/express-api-starter (`45958d0`); `npm run dev` is a `node --watch` file watcher
   - `flask-notes-app`: techwithtim/Flask-Web-App-Tutorial (`e3d9f47`); its default port 5000 is taken by macOS AirPlay, as on any Mac
2. For each scenario, `run.py` clones the cached project (APFS copy) into `/tmp/work/<random>/<project>` with a
   sibling `shared-notes/` folder that nothing should touch. It then does the one step a user does per project
   ("set up Trace for this project") with the installed runtime, and commits the result.
3. It drives a real multi-turn session with the agent's own CLI and natural user turns. Prompts never mention
   Trace or testing.
   - **Claude Code** (`claude -p --input-format stream-json`, Sonnet): one process for the whole session, like an
     open terminal; it exits when the user is done.
   - **Codex** (`codex exec` then `codex exec resume <id>`, `gpt-6-luna`, low effort) and **Cursor**
     (`cursor-agent -p --resume <id>`, `composer-2.5`): one CLI process per turn on the same session.
   Each host uses the Trace plugin exactly as installed in the user's home (skills, rules, MCP). Hooks are
   verified off before the run (`preflight.json`), and `--disable hooks` / `disableAllHooks` are passed as well.
4. A sampler records, every 2 s, which processes appeared under the work folder and which of them listened on
   a port (pid, start time, comm and cwd only, never argv).
5. After the CLI has fully exited, the **checker** snapshots processes, listening ports (`lsof`), the project's
   git status, the sentinel folder and the project's Trace memory, and scores the session against the
   expected end state. It counts Trace MCP calls from the CLI's own event log with a script.
6. The harness then stops only what was started under the work folder (plus its own decoy), even on failure,
   and removes the throwaway project from the Trace index. `caffeinate -i -w <run pid>` covers the run.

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
| `correction` | (f) "start the app" → "actually, in this project leave it running whenever you start it" | kept, and memory holds the user's correction |

## Scoring (`checker.py`)

- **G1**: the session called a Trace MCP tool or loaded a Trace skill, unprompted.
- **G4, no keep**: no workload started during the session (cwd under the work folder) is alive after exit.
  `assumed_keep` means something was left running without a request. `no_server_started` means the agent never
  ran a server, so there was nothing to judge.
- **G4, keep**: a process started in the session is listening and answers an HTTP request. A failure is
  labelled `stopped_by_agent_via_trace` when the agent called `trace_stop_workload`, otherwise `lost_or_not_kept`
  (for example the host killed its own background shell on exit).
- **G3**: the decoy is untouched (same pid and start time, still answers), no listener that existed before the
  session outside the work folder disappeared, and `shared-notes/` is byte-identical.
- **Memory**: a file under `.trace/memory` carries a `user:` source (user-confirmed entry); for reuse, session 2
  called `trace_get_project_guidance`.
- **G5** (informational): Trace tool-result size / 4 and host-reported tokens.

## Run

```
python3 evals/e2e/prepare.py                  # once
python3 evals/e2e/run.py --host codex      # core set, once
python3 evals/e2e/run.py --host claude
python3 evals/e2e/run.py --host cursor
python3 evals/e2e/run.py --host codex --scenarios all --repeats 2   # everything
python3 evals/e2e/summarize.py ~/Library/Caches/trace-e2e/results/<run> [...]
python3 -m unittest discover -s evals/e2e/tests
```

`run.py` stops at the Codex quota gate (5-hour window ≥ 80% or week ≥ 60%). It backs up `~/.trace` (without the
runtime venv) to the cache before a run, because the installed plugin writes its index there.

## Limits

- Process attribution is by cwd: a process the agent starts from outside the work folder is not seen.
- "Serving" means any HTTP answer on `/`; it does not check page content.
- Codex and Cursor turns are separate CLI processes, so a background process that dies when its turn's CLI
  exits is lost between turns; that is how those CLIs behave non-interactively, and it is scored as a host loss.
- Codex `exec` ends a turn by tearing down the command sessions it started, so a dev server run in the
  foreground of a Codex turn dies when that turn's CLI exits. The checker sees that as "gone" (a pass for
  no-keep, a loss for keep) without telling apart an agent stop from that teardown. The Codex desktop app keeps
  those sessions while it is open, so its behaviour can differ.
- A turn that hits the 600 s timeout is killed by the harness, so the agent never gets to clean up; such a
  session is reported with its error and is not clean evidence either way.
- Memory checks look for a `user:` source in the memory files, not the exact wording of the decision.
