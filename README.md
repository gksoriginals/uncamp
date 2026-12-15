# uncamp

**Resource lifecycle management for coding agents.**

[![npm](https://img.shields.io/npm/v/uncamp.svg)](https://www.npmjs.com/package/uncamp)
[![CI](https://github.com/gksoriginals/uncamp/actions/workflows/evals.yml/badge.svg)](https://github.com/gksoriginals/uncamp/actions/workflows/evals.yml)
[![License: MIT](https://img.shields.io/github/license/gksoriginals/uncamp.svg)](LICENSE)

Coding agents create and modify resources while completing tasks. Some resources should persist, some should stop, and others should be restored or removed.

uncamp helps agents make these decisions using project context, active dependencies, user preferences and persistent memory, including older leftovers from previous sessions, other agents or manual work.

Rather than blindly cleaning up after every session, uncamp gives coding agents a context-aware workflow for managing resources when they have served their purpose.

A lightweight, open-source plugin for [Claude Code](https://claude.com/claude-code), [Codex](https://github.com/openai/codex) and [Cursor](https://cursor.com). No background daemon. No separate application. No blanket cleanup rules. Session-start context supplies the host conversation ID; the agent judges when the user's objective is complete and runs the review once before its final answer.

[Install](#install) · [Quick start](#quick-start) · [How it works](#how-it-works) · [Memory](#memory) · [Safety](#safety) · [Opt out](#opt-out-of-a-host) · [Uninstall](#uninstall) · [Development](#development)

## Test the nightly

Use Node.js 22 or newer. Start with one host and a disposable project. Replace `cursor` with `codex` or `claude` as needed.

```sh
npx uncamp@nightly install --host cursor --dry-run
npx uncamp@nightly install --host cursor
npx uncamp@nightly report
```

Check the installer output for failed host commands. Start a fresh session and ask which Uncamp MCP version is loaded. Compare that with the report. The report shows local installer state only. It prints Node and runtime versions, managed host names and update status. Review it before sharing. It sends no report.

Try a normal task, a temporary preview, and a task with nothing to clean up. Tell us which host you used, what you expected, what happened and whether anything was missed, unnecessary or unsafe. Include the MCP text estimate if shown. Avoid sharing logs, paths, resource names or private prompts.

To return that host to the locally installed stable runtime, or fetch stable if absent, run this and start a fresh session.

```sh
npx uncamp@nightly rollback --host cursor
```

Stable and nightly use independent runtime and marketplace directories. Hosts on the same channel share its runtime. Project records and notes remain shared. Use separate projects for independent comparisons. Use explicit hosts in mixed installations. Older stable installers do not understand nightly ownership. Use the rollback command before reinstalling stable on a nightly host.

In a configured project, a fresh session can show the agent a short list of resource notes and a count of pending decisions. Before a related setup task, the agent reads the matching note through MCP and checks whether reuse is still safe. Allow the relevant MCP read if your host asks. A previous decision never authorizes cleanup.

Nightly builds are published manually. Re-run the nightly install command to update. To reproduce one build, replace `@nightly` with the exact version and disable auto-update in your host. The update check follows the installed channel.

## Install

Requires [Node.js](https://nodejs.org/) 22 or newer.

```sh
npx uncamp install
```

This installs for whichever of Claude Code, Codex and Cursor it finds on this machine. To choose hosts, or to preview the actions without changing anything:

```sh
npx uncamp install --host cursor
npx uncamp install --host codex,claude,cursor
npx uncamp install --dry-run
```

Run `npx uncamp --help`, or `npx uncamp <command> --help`, for every option. Unknown commands and flags are rejected before anything runs.

Install copies the runtime to `~/.uncamp/runtime`, installs the uncamp plugin (skills, MCP server and session-start context) in Claude Code and Codex, registers the local plugin session-start context plus MCP server and skills for Cursor, adds a one-line rule to each host's instructions file, and backs up every host config file it edits (`*.uncamp-backup-<time>`).

At most once per day, the plugin's session-start hook checks npm for a newer version. By default, it only nudges the agent to suggest `npx uncamp install`. To opt in to automatic updates, set `UNCAMP_AUTO_UPDATE=1` in the environment used to launch your coding agent. On detecting an update, Uncamp starts a background install for hosts already recorded in its install manifest; it does not add hosts. Automatic updates require an installation made with `npx uncamp install`; marketplace-only installs continue to show the manual command. Start a fresh agent session after an update to load the new plugin context. The result is cached under `~/.uncamp/update-check.json`; set `UNCAMP_DISABLE_UPDATE_CHECK=1` to disable checking and automatic installation (it does not cancel an update already running).

### From the plugin marketplace

The repo is also a plugin marketplace for Claude Code and Codex. This gives you the skills, MCP server (run with `npx`) and session-start context, but not the always-on rule, so `npx uncamp install` is the recommended path:

```sh
claude plugin marketplace add gksoriginals/uncamp && claude plugin install uncamp@uncamp
codex plugin marketplace add gksoriginals/uncamp && codex plugin add uncamp@uncamp
```

## Quick start

1. Install, as above.
2. In a project, ask the agent to set up uncamp. In Codex you can also run `$uncamp setup`.
3. Then work as usual:

> You: start the preview and give me the URL.
>
> The agent starts the server, notes it with uncamp, and finds no memory for it. You started nothing yourself and did not ask for it to stay, so it records "stop at the end of the task" and gives you the URL. Before replying it stops the server, checks it is gone, and records the outcome.
>
> You: actually, keep the preview running in this project.
>
> The agent revises the memory entry to "keep running", with your words as the source. From then on it leaves that preview up in this project.

## How uncamp is different

- **Resource lifecycle management, not a cleanup script.** uncamp doesn’t blindly wipe caches or kill processes on a timer. When a resource has served its purpose, the agent picks the action your project actually calls for (keeping a shared database running, stopping a finished server, restoring a temporary config change, or moving an approved build directory to Trash) so your project stays in the state you want without breaking active work.
- **Agent judgment over hardcoded rules.** The agent uses project configuration, live consumers, task context and plain Markdown guidance to choose a resource's lifecycle. It uses conversation context to identify task completion; Uncamp has no per-response Stop hook that repeats a review prompt or acts on resources.

## How it works

uncamp is only a plugin: skills, a one-line agent rule, session-start context, and a small MCP server, shown through the coding agent's own interface. There is no background process or separate app. Task-end review relies on the agent following its instructions; an abrupt exit can bypass it.

- **The agent decides.** During work, the agent records resource identities and continues your task. Before its final answer, it reviews task resources and older project leftovers from previous sessions, other agents or manual work using project configuration, scoped native inventories, historical hints and current context, reads relevant memory, investigates gaps, then decides, acts and verifies. Routine cleanup waits until task end; changing consumers or user instructions can change the decision.
- **Memory carries the decision forward.** The agent saves lasting preferences and reusable procedures as plain Markdown; routine task decisions stay in the session. Next time it reads relevant notes and checks whether they still apply.
- **You correct by talking.** If you say "keep that running" or "don't leave it up next time", the agent revises the memory entry and records your words as its source.
- **Never assume a keep.** A resource stays after the task only when you explicitly asked for it, or a memory entry you confirmed says so. Asking for a URL or a port is not a keep request.
- **The agent performs project actions.** It uses native host tools to stop a project process or move an approved file to Trash, then verifies the result. Uncamp records the chosen action and verification, manages reusable memory, and checks fingerprints and confirms disk retirements. The installer lists paths it leaves in place for you or your agent to move to Trash. It never permanently deletes files or empties the Trash.

## Memory

Each resource has a readable note such as `.uncamp/memory/postgres.md`:

```markdown
# Postgres — compose service db

## When finishing a task that started the database

Leave it running between sessions.
The user said: “Keep postgres running, I use it across sessions.”
Recheck that compose.yaml still defines this project's db service.
```

Ask the agent to show, correct or forget a note. Notes have no frontmatter or event IDs. Necessary conditions and sources are ordinary prose. Updates preserve previous text and reject stale writes. Forgetting requires exact-path approval and an agent-performed Trash move. Revision history requires separate approval.

This is a breaking memory/API redesign. Old event files are left untouched and reported as unsupported; they are not automatically migrated or followed.

## Safety

- uncamp works inside configured projects. It is not a system cleaner and does not scan the whole machine.
- A keep needs your words: either you asked for it, or they are recorded as the source of a memory entry.
- Before stopping a project process, the agent verifies its identity; Uncamp records the chosen action and verification.
- Removing anything on disk needs your explicit yes for that exact path. The agent moves approved paths to a recoverable Trash after protected-path and fingerprint checks. Irreversible native removals (such as container volumes or images) require explicit approval naming the exact resource identity.

## Opt out of a host

To keep uncamp off one host without uninstalling the others, add it to `~/.uncamp/host-opt-outs.json`:

```json
{ "hosts": ["cursor"] }
```

`UNCAMP_DISABLED_HOSTS` adds comma-separated host names (`cursor`, `codex`, `claude`) for the current process.

## Uninstall

```sh
npx uncamp uninstall
npx uncamp uninstall --host cursor
npx uncamp uninstall --dry-run
```

This removes the plugin, MCP entries, skills and runtime, and leaves each project's memory in `.uncamp/` in place.

## Development

```sh
npm install && npm run build
npm test                  # unit tests
npm run test:acceptance   # install/uninstall and MCP, in a throwaway HOME
npm run sync              # regenerate plugin manifests and the marketplace files from rules/ and package.json
npm run check:sync        # fail if any generated file is out of date
```

Publishing is automatic when a stable GitHub release is published after the release checks pass. See [npm release setup and workflow](docs/engineering.md#automated-npm-releases).

Further reading: [engineering guide](docs/engineering.md), [abstraction audit](docs/abstraction-audit.md), [release gates](docs/release-gates.md) and [eval results](docs/e2e-eval.md).

## License

[MIT](LICENSE)
