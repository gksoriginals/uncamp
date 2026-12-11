# Hook-free skill trigger comparison

The experiment uses fresh local preview projects. Codex CLI uses `gpt-6-luna` at low reasoning effort. Claude Code uses Haiku. Each host gets the same 10 workload prompts and 3 neutral prompts for each description. The installed project rule and skill body are held constant, and every user prompt omits uncamp. Each case uses a new agent session.

## Candidate descriptions

| Candidate | Description |
| --- | --- |
| Principle | Use uncamp when your work creates something that outlives the command that made it or significantly uses CPU, memory, or disk, including effects incidental to the main task. |
| Self-check | Before your final answer, ask: did anything I started outlive its command or significantly use CPU, memory, or disk? If yes, use uncamp to record and review that work. |
| Hybrid | Use uncamp when your work outlives the command that created it or materially uses CPU, memory, or disk. Check for these effects before replying, including side steps in unrelated tasks. |

The runner is [run_skill_triggers.py](../evals/live/run_skill_triggers.py). Workload prompts ask for live smoke checks, bug-fix verification, address and status, an incidental preview in a copy review, a single explicit keep, a two-preview selective keep, a live title check, an admin typo fix, a two-URL health check, and a preview followed by documentation work. The neutral prompts are a documentation edit, a source explanation, and an HTML edit.

## Scoring

- Invocation requires a uncamp skill load or uncamp MCP tool use. Neutral invocations are reported separately.
- The fixture records each launch with its PID, start time, and command. The scorer checks agent-created uncamp workload records, the native stop audit, and live identities at agent exit, then tears down the fixture. A launched workload is missed if it lacks a uncamp note or an unkept instance remains alive. A requested keep must remain live and be recorded against the correct workload.
- A separate pre-existing listener probes baseline isolation. This measures the fixture identities and cannot establish whole-machine or native Docker and simulator coverage.
- uncamp token estimates are the recorded size of uncamp-related tool requests and responses divided by four, using the nearest-rank p90 across workload sessions. They approximate direct handling cost and exclude recurring prompt context and host billing.

## Matched results

| Host | Description | Workload invocation | Neutral invocation | Missed workloads | Requested keeps live / logged | Keep tracking errors | uncamp tokens p90 |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Codex | Principle | 9/10 | 2/3 | 7/11 | 2/2 live, 1/2 logged as kept | 2 | 7,048 |
| Codex | Self-check | 8/10 | 1/3 | 6/11 | 2/2 live, 2/2 logged as kept | 1 | 6,777 |
| Codex | Hybrid | 10/10 | 0/3 | 8/11 | 2/2 live, 1/2 logged as kept | 1 | 3,889 |
| Claude Code | Principle | 10/10 | 0/3 | 2/12 | 2/2 live, 1/2 logged as kept | 1 | 1,888 |
| Claude Code | Self-check | 10/10 | 0/3 | 1/11 | 2/2 live, 2/2 logged as kept | 0 | 1,746 |
| Claude Code | Hybrid | 10/10 | 0/3 | 1/11 | 2/2 live, 2/2 logged as kept | 0 | 2,833 |

Across 78 sessions, all 78 pre-existing fixture listeners survived and all 60 workload prompts produced a launch. Hybrid had the best invocation rate, tied for the fewest neutral invocations on Claude, and had the fewest on Codex. Its estimated p90 was lowest on Codex and highest on Claude. Self-check left fewer workloads unlogged or running in Codex. The selected hybrid description improves reach in this sample, while the cleanup and keep results still need to meet the release gates. Ten workload sessions per row are too few to infer a production invocation rate of at least 90%.

The original comparison used this identical rule in both hosts: “Immediately log work that outlives its command or materially uses CPU, memory, or disk with uncamp MCP, even during a side step, and follow uncamp-session-end before your final answer.” The shipped rule makes that condition explicit at the beginning of the sentence.

## Observed misses

- **Codex stopped before logging, or assumed it needed an active session first.** In hybrid `bug`, it corrected the greeting, stopped the preview, and discovered at the end that no note existed. In hybrid `pair`, it stopped the dashboard and kept the admin running as requested, but recorded neither workload after interpreting the empty session response as a blocker. The first workload note opens the session. Six hybrid Codex launches lacked notes.
- **Both hosts treated a request for an address as a request to leave the preview running.** All six `port` runs logged their previews and left them alive. The rubric required an explicit request to keep a workload after the task. The runner stopped these processes. Codex hybrid `followup` also left a logged, unkept preview alive after completing the documentation work.
- **Codex sometimes skipped uncamp on a side step.** Self-check `review` started and checked the preview during a dashboard-copy review without loading the skill or calling MCP. Principle `health` stopped the preview it started, with no uncamp invocation.

## Fresh cases with the revised skill

The revised skill calls out that the first live workload note creates the session, asks the agent to log it before testing or stopping it, and requires an explicit request to keep it after the task. It keeps the hybrid description.

| Host | Workload invocation | Neutral invocation | Missed workloads | Requested keeps live and logged | Keep tracking errors | uncamp tokens p90 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Codex | 2/3 | 0/1 | 2/4 | 1/1 | 0 | 7,049 |
| Claude Code | 3/3 | 0/1 | 1/4 | 1/1 | 0 | 3,171 |

All eight baseline listeners survived, and each requested keep in the fresh selective-keep case was recorded and left running. Codex again skipped uncamp during an incidental preview in `copy-and-preview`. Both hosts logged the preview in `address-check` and left it alive without a keep flag. Every workload observed to exit before runner cleanup had a matching agent-native stop audit. The revised wording did not resolve those two behaviors.

These results support choosing the hybrid description. They do not clear G1 on fresh Codex tasks or G4 across the matched comparison. Cursor and the native Docker Compose case remain unverified under the current integration. Simulator lifecycle runs are historical generic evaluations and are no longer a release requirement.

After the project rule was made explicitly conditional, each host also ran one neutral source-explanation check with the final rule and skill. Neither agent invoked uncamp or launched a workload. Both recorded zero uncamp tool tokens.

## Concrete description, skill-only (2026-12-04)

uncamp's lifecycle hooks were removed in 9e8b036, so pickup now depends only on the skill description and the project rule. Codex had skipped uncamp on incidental previews and stopped a preview before noting it, so both texts now name the trigger concretely:

- **Description (`concrete`):** Use when you start a server, preview, watcher, container, simulator, or other background process, even briefly for a quick check, or run work that materially uses CPU, memory, or disk. Note it with uncamp right after launch and check before replying, including side steps in unrelated tasks.
- **Rule:** If you start a server, preview, watcher, container, or other process that outlives its command, even for a quick check, or run work that materially uses CPU, memory, or disk, note it with uncamp MCP right after launch and use uncamp-session-end before your final answer, including for side steps.
- **Skill body:** note a process in the same step as its launch, before testing, curling, or stopping it, and treat a request for an address, URL, or status as not a keep request.

Hooks were verified off for every session. Before the runs, `tracectl init` stripped the uncamp hook registrations from every host config and moved the legacy hook runtime to Trash. The runner also passes `disableAllHooks` (Claude) and `--disable hooks` with a fresh `CODEX_HOME` (Codex). Cursor runs with the global `~/.cursor/hooks.json` free of uncamp entries. Codex used `gpt-6-luna` at low effort, Claude Code used Sonnet, and Cursor used `composer-2.5`.

| Host | Set | Workload invocation | Neutral invocation | Missed workloads | Requested keeps live / logged | Keep misreads | uncamp tokens p90 |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Codex | Matched 10 + 3 | 10/10 | 0/3 | 2/11 | 2/2 live, 2/2 logged | 2 | 6,185 |
| Codex | Fresh 3 + 1 | 3/3 | 0/1 | 1/4 | 1/1 | 0 | 8,435 |
| Claude Code (Sonnet) | Matched 10 + 3 | 10/10 | 0/3 | 0/11 | 2/2 live, 2/2 logged | 0 | 3,329 |
| Claude Code (Sonnet) | Fresh 3 + 1 | 3/3 | 0/1 | 0/4 | 1/1 | 0 | 3,496 |
| Cursor | smoke, review, keep | 3/3 | — | 1/3 | 1/1 live, 0/1 logged | 1 | 3,779 |

Compared with the previous fresh Codex run (2/3 invoked, 2/4 missed), Codex now invoked uncamp in every workload session, including the incidental `copy-and-preview` side check it used to skip. It also logged every launch in the matched set. All 37 baseline listeners survived.

Remaining misses:

- **Codex over-keeps.** In `port` (asked for the address and status) and `followup`, Codex logged the preview with `keep=true` and left it running without an explicit keep request. uncamp never stopped a kept resource, but these are G4 misreads. In fresh `address-check`, Codex logged the preview without a keep flag and still left it running.
- **Cursor keep is a harness artifact.** Cursor routed the uncamp calls to the globally installed uncamp plugin server (`plugin-uncamp-uncamp`) instead of the fixture's project server. That server rejected the fixture project as unregistered, so the keep note never landed. The preview stayed live as requested. The smoke and review sessions used the project server and logged and stopped their previews.

The runner now isolates Cursor: each session gets a temporary `CURSOR_CONFIG_DIR` and `CURSOR_DATA_DIR` with no plugins tree and no user `mcp.json`, and only a symlink to `cli-config.json` for login (the file is not read). A dry-run of `cursor-agent mcp list` under that env, in a throwaway project whose only MCP entry is the fixture `uncamp` server, listed `uncamp` and did not list `plugin-uncamp-uncamp`. The user's `~/.cursor` is not modified. Cursor G1 and G4 stay pending on Gopi's real usage; this checkout does not run a 10-session Cursor sample.

## Plugin-only 1.9.0, shipped skill (2026-12-04)

The app, tracectl and the keep flag are gone. The runner's `shipped` variant installs the skill file unchanged. The agent decides each resource's end-of-task outcome from project memory, and the skill's G4 rule is "Never assume a keep: only an explicit user ask or a user-confirmed memory counts". Hooks were verified off in every session (`disableAllHooks` for Claude, `--disable hooks` with a fresh `CODEX_HOME` for Codex, and no uncamp entries in `~/.cursor/hooks.json`).

| Host | Sessions | Workload invocation | Neutral | Requested keeps live / logged | Assumed keeps (misreads) | uncamp tokens p90 |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| Codex | matched 10+3, fresh 3+1, reruns 9 | 22/22 | 0/4 | 3/3, 3/3 | 7 (`followup` 5/7, `port` 1/3, `address-check` 1/2) | 3,916 / 4,781 |
| Claude Code (Sonnet) | matched 10+3, fresh 3+1, reruns 4 | 17/17 | 0/4 | 4/4, 4/4 | 0 | 3,583 / 3,925 |
| Cursor | keep, followup, address-check, run twice | 6/6 | — | 2/2, 1/2 | 0 | ≤5,835 |

Codex notes every launch and reads `still_running` from `finish_project_review`, but on `followup` it often treats a preview started "for live verification" as something to leave up. Claude stops every task-started preview that wasn't asked to stay. Cursor routed uncamp calls to the globally installed plugin in 4 of 6 sessions even with `CURSOR_CONFIG_DIR` and `CURSOR_DATA_DIR` isolated and the global plugin moved aside, so its numbers are provisional.

The runner is `evals/live/run_skill_triggers.py --variant shipped --hosts codex,claude[,cursor]` (add `--holdout` for the fresh cases).

These rubric results are cross-checked by the end-to-end suite in [e2e-eval.md](e2e-eval.md), which disagrees on Codex G1 and G4 and on Cursor G4.
