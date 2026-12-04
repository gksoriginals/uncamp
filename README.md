# Trace

Trace is a plugin for coding agents (Claude Code, Codex and Cursor) that helps them leave the Mac the way they found it. When an agent starts a dev server, a watcher, a container or anything else that keeps running or keeps using CPU, memory or disk, Trace has it note the resource, decide what should happen to it when the work is done, and follow that decision before it replies.

Trace is only a plugin: skills, a one-line agent rule, and a small MCP server, shown through the coding agent's own interface. There are no hooks, no background process and no separate app.

## The idea

The coding agent makes the decisions. Trace gives it a per-project memory and a few safe mechanics.

- **The agent decides.** When it first meets a resource, the agent checks the project's memory. If nothing covers the resource, it looks at what started it, whether the user asked for it, and what depends on it, decides what should happen at the end of the task, and writes that decision to memory.
- **Memory carries the decision forward.** At the end of the task the agent follows the memory. Next time the same kind of situation comes up in that project, the memory is already there.
- **The user corrects by talking.** If the user says "keep that running" or "don't leave it up next time", the agent revises the memory entry and records the user's words as its source.
- **Never assume a keep.** A resource stays after the task only when the user explicitly asked for it or a memory entry the user confirmed says so. Asking for a URL or a port is not a keep request.
- **Trace does the mechanics.** Stopping a noted process with an identity check, moving a file to the Trash after safety checks, and reading and writing memory. Trace never deletes permanently and never empties the Trash.

## Example

> You: start the preview and give me the URL.
>
> The agent starts the server, notes it with Trace, and finds no memory for it. You started nothing yourself and did not ask for it to stay, so it records "stop at the end of the task" and gives you the URL. Before replying it stops the server, checks it is gone, and records the outcome.
>
> You: actually, keep the preview running in this project.
>
> The agent revises the memory entry to "keep running", with your words as the source. From then on it leaves that preview up in this project.

## Install

From this checkout:

```sh
python3 scripts/setup.py install --host auto              # detected hosts
python3 scripts/setup.py install --host codex,claude,cursor
python3 scripts/setup.py uninstall --host all              # keeps project records
```

Install also removes legacy Trace hook registrations (with a backup) and moves old Trace leftovers, such as an old `tracectl` shim, to the Trash. An old Trace app bundle is only reported; remove it yourself if you want.

Then, in a project, ask the agent to set up Trace (`$trace setup` in Codex, or "set up Trace for this project").

## Safety and privacy

- Trace works inside configured projects. It is not a Mac cleaner and does not scan the whole Mac.
- Removing anything on disk needs your explicit yes for that exact path. Files go to the Trash after protected-path and fingerprint checks.
- `record_only` projects report "Would retire" and take no disk action.
- Project records live in the project's `.trace/` folder on your Mac.

## Learn more

- [Engineering guide](docs/engineering.md): how skills, rules, MCP and memory fit together.
- [Abstraction audit](docs/abstraction-audit.md): what Trace's code still decides and why.
- [Release gates](docs/release-gates.md) and [skill-trigger results](docs/skill-trigger-eval.md).

## Licence

No licence has been chosen yet and the repository is private (open question 3 in the [PRD](docs/prd.md)).
