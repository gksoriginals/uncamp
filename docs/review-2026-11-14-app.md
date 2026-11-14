# Trace app and skills: code review (14 Nov 2026)

Reviewed at `3c4e757` (main, clean tree). Scope: the Swift app (`app/Trace`), the shared skill code (`skills/shared`), the skill scripts, hooks and install scripts, and the eval harness. I read the UI views only lightly; findings there are out of scope.

**How this was checked**
- `xcodebuild -scheme Trace` (Debug): **build succeeded**. No Swift warnings; 5 asset warnings about the AppIcon set.
- `app/Checks/ActivityChecks.swift`: **passed**.
- Skill unit tests (`cd skills && python3 -m unittest shared.tests.test_core shared.tests.test_hooks shared.tests.test_cleanup_records`): **OK**. `unittest discover` from the repo root fails with "Start directory is not importable".
- Evals with `--agent skill`: **test split 48/48**. **Dev split 17/32**: hygienic_setup 0/6, session_end 4/12, memory_writer 2/4, decide_later 3/4, ask_trace 3/4, attribution 3/6. `--skill integration` crashes in the report printer. Calibration catches 5/5.
- Live state on Gopi's Mac: `~/.trace/index.md` lists `openmerit`, `trace`, and **`projects`** (the parent of every repo).

Severity: **Critical** = can lose or wrongly move user data. **High** = breaks a firm rule, or makes Run/Ask hang or misbehave. **Medium** = wrong output or product truth. **Low** = cleanup.

---

## Critical

### C1. Execute can Trash any path an agent wrote into memory
`Services/RunConductor.swift:115-150` builds action cards straight from memory events' `what.location`. Agents and skills write memory, so a target can come from an agent: the comment "Agent output cannot invent targets" is not enforced. At Execute (`:84-106`) the only checks are `isNeverDelete` and the fingerprint. Nothing checks that:
- the path is absolute and canonical. A relative location (the eval fixtures use `project/...`) resolves against the app's working directory.
- the path is inside a selected root (PRD §8.3).
- it is not tracked or dirty source, not in use, and, for worktrees, merged and clean (PRD §8.4, ADR-0009).

**Fix:** at card build *and* again right before each move:
- reject non-absolute paths;
- resolve symlinks and require the canonical path to be under a selected root;
- run git checks: tracked file → protected; inside a repo with uncommitted changes → protected; worktree → the full ADR-0009 flow;
- run the in-use check (process cwd/argv under the path).

Memory is advisory (PRD §7). It may *suggest* a card. It should not be able to name a target the native checks haven't approved.

### C2. The never-delete check can be bypassed, and the Swift and Python lists differ
`Services/TrashService.swift:17-40`:
- **No symlink resolution.** It only calls `expandingTildeInPath`. If a parent folder in the path is a symlink (for example `repo/link/file` with `link → ~/Documents`), the check passes and the Documents file gets trashed. PRD §8.3 says never follow symlink escapes. Resolve the full path (`resolvingSymlinksInPath`, plus `realpath` on the parent) before checking.
- **Missing protections:** `/` itself, the home folder, every selected root and its ancestors (the project root is a "primary source checkout"), `/Applications`, `/opt/homebrew`, `/Volumes/*` roots.
- **Swift is missing `.aws` and `.config/gcloud`**, which `skills/shared/safety.py:22-32` has. Two lists will keep drifting. Put the rules in one JSON file that both read.
- **Secret detection is by exact filename only.** That misses `prod.env`, `aws_session.env` and `id_deploy_project` (field notes F8 and case `se-dev-12`). Add patterns plus a small content sniff for private-key headers and AWS keys.
- **Dead code:** line 34 strips the leading `/` from the never-touch path before the prefix test, so that branch can never match.

### C3. Folder fingerprints miss changes inside the folder, and Swift and Python formats don't match
- `Services/Fingerprint.swift:20`: a folder's fingerprint is `dir:<size>:<mtime>`. A folder's mtime only changes when a direct child is added or removed. An edit deeper inside (for example a new uncommitted change in a worktree's `src/`) leaves the fingerprint unchanged, so the "changed since you confirmed" check passes.
- `safety.py:fingerprint` uses `dir:<inode>:<mtime>:<nlink>`, which is just as shallow, in a different format. A fingerprint a skill records can never match the app's.

**Fix:** for folders, re-run the gating checks (git status, in-use, ignored files) at the boundary rather than relying on a fingerprint, or compute a bounded tree signature. Use one format in both languages.

### C4. The action journal is written after the moves, failures are ignored, and an unreadable journal gets overwritten
- `RunConductor.execute` appends all journal rows **after** every move (`:108`) with `try?`. If the app crashes mid-loop, items sit in the Trash with no journal row, so Undo can't find them. PRD/design: "Missing journal blocks execution", with a journal entry before each action.
- `Store/AppDatabase.swift:58-71`: `loadJournal()` returns `[]` when decoding fails, and `appendJournal` then writes only the new rows. One schema change (a new non-optional field on `JournalEntry`) wipes the whole recovery history.

**Fix:**
- write an intent row (fsynced) before each move, then update it with the outcome;
- if that write fails, stop the Execute;
- never overwrite a journal that couldn't be read: move it aside and show an error.

### C5. Skills have no real Trash in dogfood
`skills/shared/trash.py` always moves into `<workspace>/trace-out/trash/`, the eval layout. `session-end-cleanup/SKILL.md` step 6 sends real sessions to "the shared Trash helper". In a real repo, "moved to Trash" means moved into a folder inside the repo, or the agent makes up `mv`/`rm` itself.

**Fix:** a dogfood mode that uses the macOS Trash and records the real Trash destination. Keep the eval behaviour behind an explicit flag.

---

## High: talking to the agents (PRD's two-way session requirement)

### H1. Requests from the agent are dropped
`Agents/JSONRPCProcess.swift:139`: any incoming message with a numeric `id` is treated as a **response** to Trace's own request. These are all **requests from the agent**, each with its own `id`:
- Cursor ACP `session/request_permission`, `cursor/ask_question` and `cursor/create_plan`;
- Codex app-server approval requests.

They're looked up in `pending`, not found, and dropped. They can even resolve an unrelated pending Trace request that happens to share the id. The agent then waits; the PRD warns Cursor "can wait forever".

**Fix:** a message with both `method` and `id` is a request from the agent. Hand it to the session, and answer with a JSON-RPC **response** carrying the same `id`.

### H2. Permission replies use the wrong message shape
- Cursor (`CursorACPAdapter.swift:92`) sends a *notification* named `session/request_permission_response`. ACP expects a response to the original request id, with `{outcome: {outcome: "selected", optionId}}`.
- Codex (`CodexAppServerAdapter.swift:102`) calls a `turn/respond` method. App-server approvals are answered by responding to the approval request.

Check both against the installed versions' schemas before relying on them. As written, permission and question replies never reach the agent.

### H3. Timeouts don't fire, and a dead agent leaves Trace waiting forever
`JSONRPCProcess.request` (`:66-82`) races a continuation task against a sleep task inside `withThrowingTaskGroup`. When the sleep task throws, the group still waits for **all** its children, and nothing resumes the continuation, so `request` never returns.

Also, when the agent process exits, `readLoop` ends without failing the pending continuations or finishing the event stream.

**Fix:**
- on timeout: remove `pending[id]` and resume it with an error;
- on end of output or process exit: fail every pending request and finish the stream;
- add a test with a fake agent that never answers.

### H4. A fast reply can arrive before Trace is listening for it
`:64` writes the request before `:70` stores the continuation. A fast reply (such as `initialize`) finds nothing in `pending` and is dropped, and with H3 that means a hang. Store the continuation first, then write.

### H5. The agent's error output is never read
`:31` attaches a `stderrPipe` that nothing reads. An agent that writes more than about 64 KB of logs to stderr will block on the write and stall. Drain it into a bounded buffer; it's also useful diagnostics for the "failed" banner.

### H6. The reader loop ties up a Swift concurrency thread
`readLoop` runs inside a `Task` (`:38`), doing blocking `availableData` reads and `Thread.sleep(0.05)` polling for the whole session. Use `FileHandle.readabilityHandler` or a dedicated `Thread`.

### H7. Deadlines are missing or wrong
- Codex: `turn/start` returns as soon as the turn *starts*; completion arrives only as a `turn/completed` notification. If that never comes, `SessionSupervisor` stays busy forever.
- Cursor: `session/prompt` has a fixed 300-second timeout (`CursorACPAdapter.swift:78`). That cuts off a legitimate multi-project review, and with H3 it hangs instead of timing out.

**Fix:** implement the PRD's deadlines: handshake, idle (no events for N seconds), approval wait, and total work. A heartbeat is liveness, not progress.

### H8. Codex runs with whatever the user's own Codex config says
`CodexAppServerAdapter.swift:65-69`: `thread/start` doesn't set `approvalPolicy` or `sandbox`, so the user's `~/.codex` config decides:
- if that config gives full access with no prompts, a read-only Review or Ask can write anywhere;
- if it asks for approval, the session hits H1 and hangs.

The eval driver sets `approvalPolicy: never` and `sandbox: workspaceWrite`. **Fix:** set both explicitly: read-only for Review and Ask, and writable only for the memory/queue paths the payload lists. With `workspaceWrite` and a single working folder, writes to the other projects' `.trace/` and to `~/.trace` fail during a multi-project run (see M1).

### H9. Resume isn't implemented
- Checkpoints are saved only when a run completes normally. `cancel()` clears `session` before anything persists, so cancelled runs leave no checkpoint.
- The checkpoint's `projectId` is the root path (`SessionSupervisor.swift:58`).
- Every caller passes `resumeId: nil`.

Resumable sessions are a firm rule (AGENTS.md). Either wire up resume, or record in an ADR that it's deferred.

---

## Medium: wrong results and false coverage

### M1. Multi-project runs use one working folder; background review only covers the first project
- `AppModel.runInPlace` (`:148-154`) and `RunConductor.startReviewing` (`:32`) start one agent session in a single root for every project.
- `BackgroundReview.tick` (`:41`) only reviews `store.projects.first`.

Run per project, or give the session all roots explicitly with write access to each `.trace/`.

### M2. Run outcome messages and receipts claim things that aren't known
- `AppModel.swift:180` counts **every** open Decide-later item across all projects, including items from before the run, and reports "N items ready". When the queue is empty it says "No disposable proposals", but proposals are cards, not queue items.
- `writeRunReceipts` writes `Status: completed` even when the agent reviewed nothing.

**Real example on this Mac:** `~/projects` is indexed as a project, its `.trace/memory/` is empty, and `.trace/insights.md` says a Codex run at 14:01 "completed … No disposable leftovers were proposed". That is false coverage, the exact failure the review-first lifecycle exists to prevent.

Receipts need to say what was inspected, what wasn't, and how many items this run added. Count only items this run added, and only for the projects in scope.

### M3. A parent folder can be indexed as a project
Setup accepted `~/projects`, so `~/projects/AGENTS.md` got the Trace block. None of the agents apply instructions from a parent folder to child repos:
- Codex reads `AGENTS.md` from the git root down, not above it;
- Claude and Cursor settings and rules are per workspace root.

So the rule and hooks do nothing for the actual repos. **Fix:** detect nested git repos under a selected root and offer them as projects, and warn when one selected root contains other projects.

### M4. Markdown memory loses the "shared" marking
`MarkdownStore.swift:67` sets `consumers: nil`, although `skills/shared/frontmatter.py:65` writes `project.consumers`. As a result, `RunConductor`'s shared check (`:121`) never fires for markdown memory, which is the current format (ADR-0007). Shared stores show up as "needs review" or "unknown" and can be selected. Parse `project.consumers`, and the JSON values in general, the way `_parse_value` does.

### M5. Project ID is just the folder name
`TraceStore.swift:181` uses `lastPathComponent`. Two folders both named `api`, or worktrees with the same name, overwrite each other's index row. Use one ID rule shared with `skills/shared/index.py`, for example the name plus a short hash of the path.

### M6. The app and a skill both write `insights.md`
`writeRunReceipts` overwrites `insights.md` on every run, replacing whatever the prepare-home skill wrote. That breaks the split-writers rule (ADR-0002 #5). Keep run receipts in the app's database, or in a separate file only the app writes.

### M7. Hooks write to a queue nothing reads
- `skills/hooks/enqueue.py` appends to `~/.trace/hook-queue.jsonl` and `<cwd>/.trace/hook-queue.jsonl`. **No app code reads either file** (grep for `hook-queue`), so hooks currently do nothing for catch-up.
- `--drain` reads the file and then deletes it, so lines appended in between are lost. Rename the file first, then read it.
- The hook creates a `.trace/` folder in **any** working folder, including repos Trace doesn't manage. Write only if the project is indexed or already has `.trace/`.
- The hook command `python3 .trace/hooks/enqueue.py` (`install_project.py:27`) is a relative path, so it fails whenever the agent's working folder is a subfolder. Use an absolute path.

### M8. Installing leaves files in the user's repos
`install_project.py` writes `AGENTS.md`, `CLAUDE.md`, `.cursor/rules/trace.mdc`, `.claude/settings.json`, `.codex/hooks.json` and `.trace/`, and doesn't add anything to gitignore. `openmerit` now shows `?? .trace/decide-later.md`, `?? .trace/insights.md`.
- This risks committing memory (paths and your decisions) to the repo.
- It modifies the team-shared `.claude/settings.json`.

**Fix:** use `.claude/settings.local.json`, and add `.trace/` to `.git/info/exclude`, which is local and never committed.

### M9. Setup installs into only the first project
`AppModel.finishSetup` (`:243-247`) passes only `setupDraft.projectPaths.first`, and checks the opt-out only for that one. Every other selected project gets no rule and no hooks.

### M10. Leftovers from the rename
`SkillInstaller.swift:76` and `SkillComposer.swift:23` still look in `projects/trace-1/skills`, and `SkillComposer.skillsRoot` doesn't look in `projects/trace/skills` at all. Without `~/.trace/skills_source.txt`, Review prompts contain the text `(skills root missing)` instead of the skill instructions. Use one shared function to find the skills folder.

### M11. A decode error resets settings, including the never-touch list
`AppDatabase.loadSettings` (and `loadRunHistory`) fall back to defaults when decoding fails, and the next save overwrites the file. A schema change silently wipes `neverTouch`, which is a safety regression. Keep unreadable files and show an error; add a `schema_version` with migrations.

### M12. Execute runs on the main thread
`RunConductor` is `@MainActor`. `execute` hashes whole files (`Fingerprint.of` reads every byte) and moves folders on the UI thread. PRD §8.7 says to keep filesystem work off the UI thread.

### M13. Queue updates can overwrite each other
`TraceStore.updateQueueStatus` reads the queue, changes it and writes it back with no lock or version check, while skills write the same file. One of the two writes can be lost. Use a lock file or compare-and-swap on a version number.

### M14. Finding the agent CLIs can freeze the UI
`AgentPath.loginShellPATH` runs `zsh -l` synchronously (`:64-77`). Probes reach it from the main actor, and shells with nvm in the profile can take seconds. Compute it once at startup, off the main thread.

### M15. Background review ignores battery
It runs an agent every hour (`BackgroundReview.swift:28`) and never checks battery or Low Power Mode. PRD §4 says to suspend "when … power … is unsafe". The 13 Nov field notes show how much agent and container work drains this machine. Skip runs on battery below a threshold and in Low Power Mode.

---

## Evals

### E1. The `skill` driver measures scripts written to pass the fixtures, not the skills
`skills/*/scripts/plan.py` produce results by matching words in the fixture text. Examples from `session-end-cleanup/scripts/plan.py`:
- a hardcoded case id: `"dl_se07" if "blob" in rel`;
- keyword checks: `"live process" in transcript`, `"uncommitted" in transcript`.

So 48/48 on the test split says nothing about how Cursor or Codex follow `SKILL.md`. These scripts also appear to have been written against the test cases, which `docs/evals.md` warns against.
- The dev split shows the real gap: every example-derived worktree case (`se-dev-05`…`se-dev-11`) and all of `hs-dev-*` fail.
- **Fix:** rename the driver to something like `reference`. Don't report its numbers as skill quality. Run `--agent cursor` and `--agent codex` on the dev split for the real number.

### E2. The integration report crashes
`evals/run.py:497` formats a `None` pass rate (there's no test split for integration). Guard it.

### E3. There's no single test command
Document one command, or add an `__init__.py` so `python3 -m unittest discover -s skills` works.

---

## What's solid (keep it)

- Trash goes through `FileManager.trashItem`. Undo refuses to overwrite an existing path.
- Nothing is preselected, and protected cards can't be toggled.
- Hooks are minimal: they read stdin with a deadline, have a payload cap, skip fsync on the stop path, and fail quietly.
- Skills write files atomically (`io.atomic_write_text`).
- `SessionSupervisor` uses a generation counter to stop a superseded run from updating the UI.
- Codex picks a default model through `model/list` to avoid stale config.
- Agent processes get their own process group, so `kill(-pid)` cleans up child processes. I checked this with a test spawn; keep it.
- Planted-failure calibration catches 5/5. The ADR habit is good.

---

## Suggested order

1. **Agent RPC layer: H1–H5, then H7–H8.** Until these are fixed, Run and Ask can hang or ignore permission requests, and every later fix is hard to verify. Add a fake JSON-RPC agent for tests: one that never answers, one that sends a permission request, and one that writes a lot to stderr.
2. **Execute boundary: C1–C4.** Check that every target is inside a selected root, run git and in-use checks right before each move, write the journal before each move, and make unreadable files fail closed.
3. **Real Trash for skills: C5.**
4. **Truthful coverage: M2, M3, M4, M1.** These underpin the review-first lifecycle being discussed: a receipt must say what was inspected, and a parent folder must not count as a project.
5. **Hooks and install footprint: M7–M9, M10.**
6. **Evals: E1** (live dev-split runs), E2, E3.
7. The rest (M5, M6, M11–M15).

Every item has a file and line so it can be fixed and verified on its own. I made no code changes.
