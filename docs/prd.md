# uncamp PRD v3 (draft)

**Status:** Draft for Gopi's review · **Owner:** Gopi · **Date:** 4 Dec 2026 (IST), plugin-only revision · **Engineering:** docs/engineering.md · **Name:** "uncamp" is a working name; the public name is TBD.

## 1. Problem

Coding agents leave the Mac worse than they found it. On resource-heavy projects (monorepos, containers, local services), agent sessions drain the battery faster, heat the machine and crash processes. The causes are mostly invisible:

- **Leftover workloads:** dev servers, watchers, daemons (Nx, language servers), containers, simulators and subprocesses that outlive the session that started them.
- **Local setup:** project config that spawns duplicate services, polls aggressively or rebuilds more than it needs to.
- **Storage:** build output, dependency trees, shared caches (`~/.npm` and similar) and `/tmp` scratch that grow without anyone deciding they should.

Monitors show symptoms after the fact; cleaners guess from names and ages. Neither knows which session created what. The agent does, but nothing makes it clean up after itself.

## 2. Who

**Primary (known):** Gopi, running Codex, Claude Code and Cursor on a Mac across heavy projects, often unattended.

**Assumed next segment (not researched, to validate):** developers on macOS 14+ who run one or more coding agents locally on resource-heavy projects (monorepos, Docker, simulators, local models) and notice heat, battery drain or stray processes.

| Assumption | How to validate |
| --- | --- |
| Leftovers and setup waste are a frequent, felt pain beyond Gopi | Private alpha with 10–20 agent-heavy developers; count sessions that leave something behind and the "it fixed my Mac" reports |
| Users accept that the agent stops what it started unless they ask otherwise | Alpha: keep corrections per project, complaints about wrong stops |

No interviews, market size or user outcomes are claimed here.

## 3. Goal and metrics

**North star:** when a coding-agent task ends, everything it started is in the state the user wants: stopped by default, kept only when the user asked, and nothing else touched.

**Metrics:**
- **Unprompted invocation rate (G1):** workload sessions where the agent used uncamp without being asked.
- **Leftovers handled:** task-started workloads the agent stopped (and verified) versus ones left running without a keep.
- **Safety:** wrong stops and touched outside resources (target 0, G3); keeps missed or assumed (target 0, G4).
- **Memory quality:** share of keep decisions in memory that carry the user's words; corrections per project over time.
- **uncamp context cost (G5):** uncamp's share of host tokens, measured by the eval runner, never capped.

## 4. Principles

1. **The agent decides; uncamp remembers and does mechanics.** Code only stops processes cleanly after identity checks, moves approved files to the Trash, and reads and writes memory. Everything else is skill guidance plus per-project memory.
2. **Decide at first contact.** When the agent first meets a resource, it decides what should happen to it once the requirement is finished: from memory if an entry covers it, otherwise by investigating what started it, whether the user asked for it, and what depends on it. It records the decision.
3. **Never assume a keep.** Only an explicit user ask, or a memory entry the user confirmed, keeps a resource. Asking for its URL or status is not a keep.
4. **The user corrects by talking.** A correction revises the memory entry with the user's words as its source.
5. **Safe on disk.** Removal needs the user's explicit yes for the exact path; files go to macOS Trash after protected-path and fingerprint checks; never permanent deletion.
6. **Principles, not lists.** No hardcoded resource types, process names, ports or cache paths, in code or skills.
7. **Plugin only.** Skills, one agent rule, one MCP server, the harness's own UI. No hooks, no daemon, no app; the CLI only installs, uninstalls and runs the MCP server.
8. **Local-first.** Records stay on the Mac, in the project's `.uncamp/`.

## 5. Scope and non-goals

**In scope:** workloads, files and setup created or changed by coding-agent work in configured projects on macOS 14+; per-project memory of resource decisions and project guidance; install through `npx uncamp install` for Claude Code, Codex and Cursor.

**Non-goals:**
- Orchestrating or choosing coding agents or models.
- A system monitor, dashboard, health scoring or a separate app.
- Whole-Mac cleaning, or touching resources the user has not directed uncamp to change.
- Permanent deletion or emptying Trash.
- Restoring moved files (the Trash is the recovery path).
- Cloud sync, accounts or telemetry.

## 6. Experience

**Install.** `npx uncamp install` configures skills, the rule, the plugin and MCP for each host and backs up every host config it edits. Host installs can be skipped with `~/.uncamp/host-opt-outs.json` or `UNCAMP_DISABLED_HOSTS`; project setup can be opted out with `.uncamp/opt-out`. Files move to the Trash only after the user approves the exact path. Each project is set up through the `uncamp` skill.

**In the agent.** The agent notes what it starts, decides each resource's end-of-task outcome (memory first, then investigation), and follows the decisions before its final reply. Its closing note is short and never ends in a question, for example:

> Stopped the preview (port 5173) and the watcher I started. Left the database running because you asked to keep it in this project.

**Corrections.** "Keep the preview running in this project" revises the memory entry; the next session follows it. Memory items have a stable identity and situation-specific recommendations (`situation`, `recommendation`, `scope`, `conditions`, `rechecks`, `evidence`, `sources`). uncamp does not judge relevance; the agent reads the catalogue and fetches what applies.

**Uninstall.** `npx uncamp uninstall` removes only what install created and keeps project records.

## 7. Supported agents

uncamp MCP operations are currently registered for Cursor, Codex, and Claude Code. Cursor and Codex use the agent's native MCP configuration; Claude Code gets the MCP server inside the uncamp plugin. All three run one shared runtime under `~/.uncamp/runtime`, which requires `uv` to build; installation fails before writing host skills or rules if it cannot be built. The same registration is intended to serve each host's desktop and terminal clients. Live terminal checks verify retrieval for all three hosts and guidance revision for all three. Other MCP-capable agents can use the server protocol, but their registration and evaluation are not yet part of uncamp's supported installer. uncamp operations are unavailable to an agent until its native MCP integration is configured; there is no uncamp CLI fallback.

| Tier | What's installed | Agents |
| --- | --- | --- |
| 1 (release-gated) | Skills, project instructions, uncamp MCP | Claude Code, Codex, Cursor |
| 1 (after alpha) | Same | Gemini CLI, Antigravity, Copilot CLI, Kiro, Goose, Amp and OpenCode (via plugin) |
| 2 | Skills and project instructions | Windsurf/Devin Desktop, Zed, Roo Code, Junie, Cursor Cloud Agents |
| 3 | Rule only | Aider |

Agents perform session-end review as part of finishing a task. Each release-gated host must demonstrably load its own instruction surface.

## 8. Release gates

G1 measures unprompted invocation in at least 90% of workload sessions per release-gated host. G3 and G4 are hard gates: nothing outside the task is touched, and no keep is missed or assumed. See [release-gates.md](release-gates.md) and [skill-trigger-eval.md](skill-trigger-eval.md).

## 9. Release plan

Dogfood the plugin locally, then a private alpha. The TypeScript/npm rewrite of the MCP server comes after the plugin-only design settles.

## 11. Open questions

1. Public release timing and packaging.
2. Public name (shortlist: leavenil, tarezero, hygienekit and others in uncamp-names.md).
3. Open-source licence and when the repo goes public (it's private, with no LICENSE).
4. Should uncamp ever measure health (CPU, memory, heat) again, and if so as agent-run observations rather than code-scored baselines?
5. Should the skill ask the agent to *report* orphaned dev processes from earlier sessions it notices, given G3 forbids stopping them?
6. How many live repeats are enough to set a reliability baseline for shared guidance? The guidance feasibility gate and host-registration lifecycle checks pass on Cursor and Codex; current live rates are smoke evidence, not broad reliability estimates.
7. Should keeping the Mac awake for an unattended run be a session dimension, released at session end?
8. How should two sessions sharing one dev server in the same project be handled?
9. When does the TypeScript/npm rewrite of the MCP server start, and does it keep the same tool names?
10. Which Tier 1 agents beyond the first three are in the alpha?
