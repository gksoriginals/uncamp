# uncamp

Remembers what your coding agents start, and makes sure they clean up after themselves.

[![npm](https://img.shields.io/npm/v/uncamp.svg)](https://www.npmjs.com/package/uncamp)
[![CI](https://github.com/gksoriginals/uncamp/actions/workflows/evals.yml/badge.svg)](https://github.com/gksoriginals/uncamp/actions/workflows/evals.yml)
[![License: MIT](https://img.shields.io/github/license/gksoriginals/uncamp.svg)](LICENSE)

<!-- demo: add a short GIF of an agent starting a preview, then stopping it when the task ends -->

A plugin for [Claude Code](https://claude.com/claude-code), [Codex](https://github.com/openai/codex) and [Cursor](https://cursor.com). The agent decides what to stop, using per-project memory you can see and edit, instead of hardcoded process killers or hooks.

[Install](#install) · [Quick start](#quick-start) · [How it works](#how-it-works) · [Memory](#memory) · [Safety](#safety) · [Opt out](#opt-out-of-a-host) · [Uninstall](#uninstall) · [Development](#development)

## Install

Requires [Node.js](https://nodejs.org/) 22 or newer.

```sh
npx uncamp install
```

This installs for whichever of Claude Code, Codex and Cursor it finds on this Mac. To choose hosts, or to preview the actions without changing anything:

```sh
npx uncamp install --host cursor
npx uncamp install --host codex,claude,cursor
npx uncamp install --dry-run
```

Run `npx uncamp --help`, or `npx uncamp <command> --help`, for every option. Unknown commands and flags are rejected before anything runs.

Install copies the runtime to `~/.uncamp/runtime`, installs the uncamp plugin (skills and MCP server) in Claude Code and Codex, registers the MCP server and skills for Cursor, adds a one-line rule to each host's instructions file, and backs up every host config file it edits (`*.uncamp-backup-<time>`).

### From the plugin marketplace

The repo is also a plugin marketplace for Claude Code and Codex. This gives you the skills and the MCP server (run with `npx`), but not the always-on rule, so `npx uncamp install` is the recommended path:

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

## How it works

uncamp is only a plugin: skills, a one-line agent rule, and a small MCP server, shown through the coding agent's own interface. There are no hooks, no background process and no separate app.

- **The agent decides.** During work, the agent records resource identities and continues your task. Before its final answer, it reviews task resources and older project leftovers from previous sessions, other agents or manual work using project configuration, scoped native inventories, historical hints and current context, reads relevant memory, investigates gaps, then decides, acts and verifies. Routine cleanup waits until task end; changing consumers or user instructions can change the decision.
- **Memory carries the decision forward.** The agent saves lasting preferences and reusable procedures as plain Markdown; routine task decisions stay in the session. Next time it reads relevant notes and checks whether they still apply.
- **You correct by talking.** If you say "keep that running" or "don't leave it up next time", the agent revises the memory entry and records your words as its source.
- **Never assume a keep.** A resource stays after the task only when you explicitly asked for it, or a memory entry you confirmed says so. Asking for a URL or a port is not a keep request.
- **uncamp does the mechanics.** Stopping a noted process with an identity check, moving a file to the Trash after safety checks, and reading and writing memory. uncamp never deletes permanently and never empties the Trash.

## Memory

Each resource has a readable note such as `.uncamp/memory/postgres.md`:

```markdown
# Postgres — compose service db

## When finishing a task that started the database

Leave it running between sessions.
The user said: “Keep postgres running, I use it across sessions.”
Recheck that compose.yaml still defines this project's db service.
```

Ask the agent to show, correct or forget a note. Notes have no frontmatter or event IDs. Necessary conditions and sources are ordinary prose. Updates preserve previous text and reject stale writes. Forgetting uses exact-path approval and Trash; revision history is a separate explicit scope.

This is a breaking memory/API redesign. Old event files are left untouched and reported as unsupported; they are not automatically migrated or followed.

## Safety

- uncamp works inside configured projects. It is not a Mac cleaner and does not scan the whole Mac.
- A keep needs your words: either you asked for it, or they are recorded as the source of a memory entry.
- Stopping a noted process requires an identity check, so the wrong process is not killed.
- Removing anything on disk needs your explicit yes for that exact path. Files go to the Trash after protected-path and fingerprint checks.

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

You can ask: “Analyze this project's resources and clean up what is no longer needed.” The agent follows the same project review even if it starts nothing. “Analyze only” does not execute cleanup. Missing keep instructions trigger research, not removal permission; active or uncertain consumers stay untouched. Retiring anything on disk still needs approval for the exact path and goes to Trash.

uncamp's important activity updates use 🏕️. Reviews and outcomes stay readable as Markdown in apps and terminals. On request, recorded resources appear as an inline table; use `/uncamp:resources` in Claude Code or select the resources skill in other hosts. Related notes open in the coding agent's own internal editor. No separate editor or app is launched. A temporary footer labels the observed MCP text estimate and marks full trace token usage unavailable when the host does not expose it.

Context efficiency: resource registration returns identity without repeating memory catalogues. The agent reuses applicable task context and guidance, fetches missing or changed details, and reads historical summaries in pages (following continuation for complete coverage). Full historical evidence and revision lists are requested only when needed. Unchanged explanatory follow-ups do not trigger another sweep. Shared resource Markdown remains portable across agents; native memories already supplied are optional hints. The diagnostic footer uses an existing response, never an extra status call.

At every task-end or explicit resource review, including first setup and reviews with existing records, the agent consults its own project-relevant native memories where supported and current project evidence, researches resource consumers and proposes what to do. Missing memory/provider access is reported as a coverage gap. Setup and status do not authorize cleanup. Closed tasks now remain in history with distinct successor IDs; the same chat can complete multiple tasks without losing earlier receipts. Start a fresh agent session after installing to load new tools and rules.
