# Trace

<p align="center">
  <img src="app/Trace/Assets.xcassets/TraceMark.imageset/trace-mark.png" alt="Trace radar mark" width="112">
</p>

**Trace's goal is the Mac's idle baseline: when a coding session ends, the Mac is back to how it was before the agent started.** Trace helps keep a developer's Mac clean by managing resources created or used during coding work. It helps coding agents find and understand project resources, keep useful ones, and clean up leftovers safely.

Coding agents can leave behind running processes, temporary files, build data, caches, containers, simulator state, and setup changes. Trace connects these resources to the projects and sessions that use them, so the agent can make informed decisions and the user can see what happened.

![Trace demo: a Claude Code session starts a dev server and a detached build daemon; when the session ends, Trace stops both and the ports are back to baseline](docs/trace-demo.gif)

*Recorded from a real terminal with [vhs](https://github.com/charmbracelet/vhs): one Claude Code session in a Trace-configured project. The agent starts a dev server and a build daemon and is not asked to keep them; after the session ends nothing is listening on their ports.*

## The distinctive idea

Trace does not guess that a file or process is unwanted because its name looks familiar. The coding agent brings the judgment: it investigates what a resource does, who depends on it, whether it can be recreated, and whether it should stay. When the answer is unclear, the agent can research the resource and ask the user.

Trace makes that judgment actionable and safer. It gives the agent project context and session evidence, remembers the user's instructions, checks identity and consumers, and records decisions and outcomes. Research establishes the recommendation and native method; removal still requires the user’s explicit yes for the exact change. In `record_only`, the agent reports explicitly directed, complete pre-existing changes as “Would retire” for review and takes no disk or tool-managed action.

## How Trace works

```mermaid
flowchart LR
    A[Project work] --> B[Agent investigates resources]
    B --> C[Trace checks scope, identity, and project evidence]
    C --> D[Keep, stop, preview, or retire by the native lifecycle]
    D --> E[Record the outcome]
```

The agent brings the resource judgment. Trace connects it to the project and session, applies the relevant checks, and records what happened. Trace uses skills and project instructions to reach the agent during normal work and before its final reply. There are no lifecycle hooks.

## Examples

### A development server left running

**Example flow:** Start preview → record its process identity → session ends → Trace verifies and stops it unless the project says to keep it. If identity is uncertain, Trace leaves it running for review.

This ties workload cleanup to the session that started it, rather than stopping every process with a familiar name.

### A generated project artifact

**Example flow:** Agent establishes the exact file is obsolete, checks consumers and source-of-truth risk, presents the exact action, then moves it to macOS Trash after the user says yes and records the result. If evidence is incomplete, the file stays untouched. In `record_only`, the agent reports “Would retire” and the evidence without moving it.

Trace keeps the item recoverable in Trash. The user decides when to empty Trash.

### A project-specific exception

One project relies on a local service that should remain running between sessions. After identifying its exact project scope and researching its lifecycle, the agent records a project-specific keep instruction in Item / Actions. Future sessions reuse it while its conditions hold. The instruction describes this resource and project; it does not create a global rule for that kind.

### A possibly obsolete resource

At task completion, the agent reviews resources the task created or changed. It examines a pre-existing resource only when the user explicitly directs Trace to change that exact resource, then checks supersession, current and cross-project consumers, source-of-truth and recreation risk, and the documented native lifecycle. In `record_only`, a complete decision is reported as “Would retire” with evidence and reason. In `default`, complete research supports a recommendation; removal still requires the user’s explicit yes for the exact action. Without it, leave the resource untouched and explain what evidence is missing. Files go to Trash after protected-path and fresh fingerprint checks.

## What Trace manages

Trace's scope is resources connected to coding work in configured projects:

- **Active workloads:** processes started for project sessions, with identity and ownership checks before stopping.
- **Stored project resources:** files and generated artifacts the agent has investigated, with evidence-backed recommendations, explicit user approval, and Trash flows.
- **Project setup and decisions:** setup changes, keep preferences, ignored items, protected paths, and durable Item / Actions instructions.
- **Session effects:** available baseline comparisons for workloads, memory, CPU, storage, and usage, shown alongside the recorded session history.

The agent chooses what to inspect and decides whether a resource is unwanted. Trace provides an optional, limited storage-facts shortcut, not an exhaustive inventory. Measurements may be partial when a host starts late or a path cannot be read.

## Trace for macOS

`tracectl` is the source of truth; the native Mac app is a UI over it. The app is the place to manage configured projects and review their resource history. It shows project instructions and activity, session records and impact; supports project discovery and setup; and lets the user set project preferences, ignored items, and protected paths. It can also launch an agent-led review.

The app launches deep reviews through Cursor or Codex. Trace skills and lifecycle adapters also support other coding-agent hosts, with lifecycle capabilities varying by host. The coding agent performs resource investigation and proposes actions; the app itself does not move project files to Trash.

## Safety and privacy

- Trace works within configured project-work scope; it is not a general-purpose Mac cleaner.
- `record_only` projects report evidence-backed, explicitly directed pre-existing changes as “Would retire” but do not retire disk or tool-managed resources. The agent still stops its unkept, task-owned workloads before replying.
- In `default`, current research supports a recommendation; removal still requires the user’s explicit yes for the exact change. Trace rechecks identity and moves files to Trash, never permanently deleting them.
- Session-owned workloads stop by default after identity verification, unless a keep preference applies. Uncertain ownership is left for review.
- Project records are stored locally in the project's `.trace/` directory. App settings and presentation history are stored locally on the Mac.
- Trace does not scrape credential files. A review that invokes Cursor or Codex may send the selected project scope and prompt to that provider.

## Try Trace from this checkout

Install Trace skills for a detected agent:

```sh
./scripts/install-skills.sh --host auto
```

Or choose a host explicitly:

```sh
./scripts/install-skills.sh --host cursor
```

Connect a project and install its agent instructions.

```sh
./cli/trace_runtime/scripts/tracectl init --project /path/to/project --host cursor --mode local
```

Start a coding-agent session in that project. The installed rule tells the agent to log resource-producing work as it happens and use the session-end skill before its final answer. It stops verified, unkept workloads through the project's native commands, records outcomes in Trace MCP, and closes the Trace record. Use `tracectl doctor` to check the native installation.

If you install the skills and MCP server separately, add the [one-line Trace rule](agent-rules/project-rule.md) to the project instructions your host reads. Use `AGENTS.md` (or an existing `AGENTS.override.md`) in Codex, `CLAUDE.md` in Claude Code, or an always-applied `.cursor/rules/trace.mdc` in Cursor. On upgrade or uninstall, Trace removes recognized legacy registrations from host settings after backing up the original files beside them.

## Learn more

- [Engineering guide](docs/engineering.md) — how the app, agent skills, CLI, session lifecycle, and local records fit together.
- [CLI contract](docs/cli-contract.md) — command and JSON interfaces.
- [Release gates](docs/release-gates.md) — the live-session bar a release must meet (G1–G7).

## Licence

No licence has been chosen yet and the repository is private. The licence and the date the repository goes public are open question 3 in the [PRD](docs/prd.md).
