# Install uncamp

uncamp is a plugin for Claude Code, Codex and Cursor. It gives the agent a per-project memory (plain markdown you can read and edit) and a few safe mechanics, so the agent decides what to stop when its work is done. No hooks, no background process.

If you are a coding agent and your user asked you to install this plugin, follow the steps below in order. Do the steps yourself; only stop to ask the user where noted.

- Package: `uncamp` on npm (MIT). Source: https://github.com/gksoriginals/uncamp
- Needs: macOS, Node.js 22 or newer, and network access for `npx`.

## 1. Check Node

```sh
node --version
```

It must print `v22` or higher. If it does not, tell the user to install Node.js 22 and stop; do not install Node yourself.

## 2. Install for your own agent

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

Then, in a new session, these 20 tools should be available. Hosts may prefix the names (Claude Code shows them as `mcp__plugin_uncamp_uncamp__uncamp_note_workload`, for example):

- Memory and guidance: `uncamp_get_project_guidance`, `uncamp_record_project_guidance`, `uncamp_record_resource_decision`, `uncamp_record_verified_outcome`, `uncamp_list_memory`, `uncamp_view_memory`, `uncamp_edit_memory`, `uncamp_delete_memory`, `uncamp_clear_project_memory`
- Workloads and session: `uncamp_note_workload`, `uncamp_stop_workload`, `uncamp_finish_session`, `uncamp_get_session_status`
- Project: `uncamp_setup_project`, `uncamp_review_project`, `uncamp_get_project_status`, `uncamp_get_project_preferences`, `uncamp_update_project_preferences`, `uncamp_remove_project`
- Files: `uncamp_move_to_trash`

The four skills are `uncamp`, `uncamp-session-end`, `uncamp-memory-writer` and `uncamp-hygienic-setup`.

If the tools are missing, run the install again, start a new session, and check the list commands above. If they are still missing, report the integration failure to the user instead of working around it.

## 5. First thing to try

In a project (a git repository), ask:

1. "Set up uncamp for this project." (In Codex you can also say `$uncamp setup`.) The agent calls `uncamp_setup_project` for the project root and your host.
2. "Start the dev server and give me the URL." The agent should note the server with `uncamp_note_workload`, record what to do with it at the end of the task with `uncamp_record_resource_decision`, and stop it (with `uncamp_stop_workload`) before it answers, unless you asked to keep it.
3. "What does uncamp remember?" The agent calls `uncamp_list_memory` and summarises it. Say "keep the preview running in this project" and it revises the entry with your words as the source.

## Rules the agent follows

- Never assume a keep. A resource stays after the task only if the user asked for it or a memory entry the user confirmed says so.
- Edit or forget memory only when the user asks, in their words.
- Removing anything on disk needs the user's yes for that exact path, and goes to the Trash.

## Opt out and uninstall

Keep uncamp off one host: put `{"hosts":["cursor"]}` in `~/.uncamp/host-opt-outs.json`, or set `UNCAMP_DISABLED_HOSTS=cursor`.

Remove it (project memory in each project's `.uncamp/` is kept; files go to the Trash):

```sh
npx uncamp uninstall                  # every host it installed
npx uncamp uninstall --host cursor    # one host
npx uncamp uninstall --dry-run
```

Help for any command: `npx uncamp <command> --help`. More: https://github.com/gksoriginals/uncamp
