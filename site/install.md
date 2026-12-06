# Install uncamp

uncamp helps Claude Code, Codex and Cursor review project resources and choose what should happen to them. Cleanup may mean stopping a finished dev server, moving an approved generated directory to Trash or removing an approved temporary container. Other cases may call for restoring a setup change, archiving an artifact or leaving a shared database running. The agent captures identities during work, then reconciles task resources and context before its final answer, researches gaps, chooses the native action supported by the evidence and user's instructions, and verifies the result. Reusable procedures live in resource-named Markdown files; task decisions and outcomes stay in task state. User corrections refine future guidance. There are no hooks, daemon or separate app.

**Version:** this workflow requires 0.6.0 or later. Check `npm view uncamp version` before installing; if that release is unavailable, use [source installation](#source-install). Earlier versions may have a narrower resource review scope or older memory interface.

If you are a coding agent and your user asked you to install this plugin, follow the steps below in order. Do the steps yourself; only stop to ask the user where noted.

- Package: `uncamp` on npm (MIT). Source: https://github.com/gksoriginals/uncamp
- Needs: macOS, Node.js 22 or newer, and network access for `npx`.

## 1. Check Node

```sh
node --version
```

It must print `v22` or higher. If it does not, tell the user to install Node.js 22 and stop; do not install Node yourself.

## 2. Install for your own agent

### Source install

To use the latest source, build a checkout. Choose a checkout location outside the user's working project; use an existing uncamp checkout if one is already available rather than overwriting it.

```sh
git clone https://github.com/gksoriginals/uncamp.git
cd uncamp
npm ci
npm run build
node dist/cli.js install --host claude    # use codex or cursor for your own host
```

This runs the same installer and copies the built runtime into the host integration. The remaining verification steps apply to that installed build.

### Published npm package

Use this path for the published version after checking it is 0.6.0 or later for the workflow shown here.

Pick the line for the agent you are. Run it from any directory.

```sh
npx uncamp install --host claude    # Claude Code
npx uncamp install --host codex     # Codex
npx uncamp install --host cursor    # Cursor
```

To preview first, add `--dry-run`: it prints what would change and changes nothing.

Only install for another agent if the user asks. `npx uncamp install` with no `--host` installs for every one of Claude Code, Codex and Cursor whose folder (`~/.claude`, `~/.codex`, `~/.cursor`) exists. `--host` takes a comma-separated list, for example `--host codex,cursor`.

The command prints one line of JSON: `{"status":"installed","actions":[...]}`. Success means `status` is `installed` and the actions include `installed <host>` for each host you asked for. Errors go to stderr with exit code 2.

What it does: copies the runtime to `~/.uncamp/runtime`, registers the MCP server named `uncamp`, installs the plugin and four skills for the host, adds a short rule to the host's instructions file, and backs up every host config file it edits next to it as `*.uncamp-backup-<time>`. Re-running it is safe.

Per host:

| Host | What changes |
| --- | --- |
| Claude Code | Plugin `uncamp@uncamp-local` (skills and MCP server, user scope) from the local marketplace at `~/.uncamp-plugins/marketplace`, rule in `~/.claude/CLAUDE.md` |
| Codex | Plugin `uncamp@uncamp-local` (skills and MCP server) from the same marketplace, rule in `~/.codex/AGENTS.md` |
| Cursor | `uncamp` in `~/.cursor/mcp.json`, skills in `~/.cursor/skills`, rule `~/.cursor/rules/uncamp.mdc`, rule-only plugin in `~/.cursor/plugins/local/uncamp` |

For Claude Code and Codex the installer runs the host's own CLI. If its output contains `claude CLI unavailable or failed; run manually: ...` or `codex CLI unavailable or failed; run manually: ...`, run the commands it prints. They are:

```sh
claude plugin marketplace add ~/.uncamp-plugins/marketplace --scope user
claude plugin install uncamp@uncamp-local --scope user
codex plugin marketplace add ~/.uncamp-plugins/marketplace
codex plugin add uncamp@uncamp-local
```

If the install fails with `uncamp MCP server is already in use by another configuration`, another entry named `uncamp` exists. Show the user that error and stop; do not delete their entry.

## 3. Start a new session

Agents load MCP servers and skills when a session starts. Tell the user to start a new session (a new Claude Code or Codex session, or restart Cursor) in the project they want to use. The session you are in may not see the new tools.

## 4. Verify

Check that the host registered the server:

```sh
claude plugin list     # Claude Code: uncamp@uncamp-local, Status: enabled
claude mcp list        # Claude Code: plugin:uncamp:uncamp ... Connected
codex plugin list      # Codex: uncamp@uncamp-local  installed, enabled
codex mcp list         # Codex: uncamp ... enabled
cursor-agent mcp list  # Cursor: uncamp ... (~/.cursor/mcp.json)
```

Then, in a new session running the 0.6.0 build, these 14 tools should be available. Hosts may prefix the names, for example `mcp__plugin_uncamp_uncamp__uncamp_note_resource`:

- Project: `uncamp_setup_project`, `uncamp_remove_project`, `uncamp_get_status`, `uncamp_set_protected_paths`
- Memory: `uncamp_list_memory`, `uncamp_read_memory`, `uncamp_write_memory`
- Task resources: `uncamp_note_resource`, `uncamp_record_decision`, `uncamp_report_completion`, `uncamp_finish_session`
- Project resource review: the agent researches and performs appropriate native lifecycle actions; uncamp records the chosen action and verification evidence. `uncamp_inspect_path` measures an exact path before approved disk retirement.

The four skills are `uncamp`, `uncamp-session-end`, `uncamp-memory-writer` and `uncamp-hygienic-setup`.

If the tools are missing, run the install again, start a new session, and check the list commands above. If they are still missing, report the integration failure to the user instead of working around it.

## 5. First thing to try

In a project (a git repository), ask:

1. "Set up uncamp for this project." (In Codex you can also say `$uncamp setup`.) The agent calls `uncamp_setup_project` for the project root and your host.
2. "Start the dev server and give me the URL." The agent captures its identity with `uncamp_note_resource` and continues your task. Before finishing, it reviews task resources and older project leftovers with `uncamp_get_status` (`include_previous_sessions: true`) and native project inventories, accounts for changed consumers and instructions, reads relevant guidance, investigates gaps and records a decision with `uncamp_record_decision`. Then it performs the researched project-native lifecycle action using the agent's tools and verifies current state. Clear, evidence-backed, reversible actions can proceed within the user's request; explicit keeps and irreversible-action approvals still apply.
3. "What does uncamp remember?" The agent lists and reads the project's Markdown notes. A routine server start does not automatically create a permanent preference. Say "always leave the preview running in this project" to give a lasting correction; the agent updates the relevant note with your words.

## Guidance and safety

The agent does not wait for the user to invent a resource plan. It researches each resource and records the appropriate next step. Save supported reusable findings with `uncamp_write_memory`: a filename such as `preview.md`, a resource title and situation headings followed by natural-language recommendations. Omit `expected_hash` when creating a note; use its current read hash when revising it. No frontmatter or event metadata is required.

- Current user corrections override the relevant guidance. Preserve unrelated situations and never invent user confirmation.
- A keep needs an explicit user request to leave the resource after the task, or a user-confirmed preference. A URL/status request does not count.
- Research and memory never authorize disk retirement. Measure the exact path with `uncamp_inspect_path`, obtain approval for that exact path, check protections and recheck its fingerprint immediately before using the platform's native Trash. Files go to Trash, never permanent deletion.
- Stops and Trash moves record their own verified results. Native actions use `uncamp_report_completion`. Unresolved work blocks successful session closure; leave uncertain resources untouched and report the blocker.
- Forget only the exact memories the user requests. Notes and revision history require their own approved scope; do not clear unrelated records.

## Opt out and uninstall

Keep uncamp off one host: put `{"hosts":["cursor"]}` in `~/.uncamp/host-opt-outs.json`, or set `UNCAMP_DISABLED_HOSTS=cursor`.

Remove it (project memory in each project's `.uncamp/` is kept; files go to the Trash):

```sh
npx uncamp uninstall                  # every host it installed
npx uncamp uninstall --host cursor    # one host
npx uncamp uninstall --dry-run
```

Help for any command: `npx uncamp <command> --help`. More: https://github.com/gksoriginals/uncamp

## Project resource review on request

Ask: “Review this project's resources and handle what should change.” This also covers resources created by previous sessions, other agents or manual work. The agent consults project configuration, scoped native inventories, relevant memory and `uncamp_get_status` with `include_previous_sessions: true`, then rechecks current identities, consumers and native lifecycle. Historical records are clues, not proof a resource is unused.

“Review only; don’t change anything” makes no resource changes. No keep instruction triggers research, not permission to infer disuse. The agent checks active resources for consumers and dependencies; explicit keeps, shared resources and uncertain candidates remain untouched. A broad resource-handling request still requires separate approval for each exact disk path before checked native Trash retirement.

## Review and edit guidance

Ask “Show the project resource review” or “Change how this resource is managed.” The agent uses `uncamp_get_status` to show an inline Markdown table when requested. In Claude Code, use `/uncamp:resources`; in other hosts, select the resources skill or ask in plain language. No MCP App panel or browser view is used. Resource edits open the matching note in the coding agent's internal file/artifact editor where available; terminal clients get inline Markdown and a full file link. No external editor is launched. A baseline revision is preserved before opening; agent saves use hashes, while manual internal-editor saves use the editor's concurrency behavior.

Occasional 🏕️ updates mark actual resource/memory activity, never coding or publishing uncamp. The temporary final footer reports a partial character-based MCP text estimate and marks the full trace-token total unavailable. It is not a bill or a count of all reasoning, progress, schemas, instructions or replayed context. Host support and measured coverage must not be invented.

Context efficiency: resource registration returns identity without repeating memory catalogues. The agent reuses applicable task context and guidance, fetches missing or changed details, and reads historical summaries in pages (following continuation for complete coverage). Full historical evidence and revision lists are requested only when needed. Unchanged explanatory follow-ups do not trigger another sweep. Shared resource Markdown remains portable across agents; native memories already supplied are optional hints. The diagnostic footer uses an existing response, never an extra status call.

At every task-end or explicit resource review, including first setup and reviews with existing records, the agent consults its own project-relevant native memories where supported and current project evidence, researches resource consumers and proposes what to do. Missing memory/provider access is reported as a coverage gap. Setup and status do not authorize resource changes. Closed tasks now remain in history with distinct successor IDs; the same chat can complete multiple tasks without losing earlier receipts. Start a fresh agent session after installing to load new tools and rules.
