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

Trace makes that judgment actionable and safer. It gives the agent project context and session evidence, remembers the user's instructions, checks ownership and identity, requires consent for disk cleanup, and records the outcome. The result is resource management that adapts to the project instead of relying on a fixed list of cleanup rules.

## How Trace works

```mermaid
flowchart LR
    A[Project work] --> B[Agent investigates resources]
    B --> C[Trace checks ownership and user rules]
    C --> D[Keep, stop a workload, or Trash an approved file]
    D --> E[Record the outcome]
```

The agent brings the resource judgment. Trace connects it to the project and session, applies the relevant checks, and records what happened. Lifecycle hooks provide session cues; they do not independently classify resources or remove files. Trace does not continuously monitor the Mac.

## Examples

### A development server left running

**Example flow:** Start preview → record its process identity → session ends → Trace verifies and stops it unless the project says to keep it. If identity is uncertain, Trace leaves it running for review.

This ties workload cleanup to the session that started it, rather than stopping every process with a familiar name.

### A generated project artifact

**Example flow:** Agent investigates the file → user approves that specific item → Trace rechecks its identity → Trace moves it to macOS Trash and records the result. If the file changed or is protected, Trace refuses the move.

Trace keeps the item recoverable in Trash. The user decides when to empty Trash.

### A project-specific exception

One project relies on a local service that should remain running between sessions. After identifying its exact project scope and researching its lifecycle, the agent records a project-specific keep instruction in Item / Actions. Future sessions reuse it while its conditions hold. The instruction describes this resource and project; it does not create a global rule for that kind.

### A possibly obsolete resource

When asked to tidy a project or when work affects a related resource pool, the agent checks whether current project sources still reference each candidate and whether another configured project consumes it. Supersession and documented lifecycle conditions lead the review; project-relative inactivity is supporting evidence. The agent presents exact candidates, evidence, uncertainty, and recovery options for approval. Trace records the proposal, decision, verified result, and any reliably measured impact. Every removal needs explicit approval and an identity recheck.

## What Trace manages

Trace's scope is resources connected to coding work in configured projects:

- **Active workloads:** processes started for project sessions, with identity and ownership checks before stopping.
- **Stored project resources:** files and generated artifacts the agent has investigated, with guarded approval and Trash flows for cleanup.
- **Project setup and decisions:** setup changes, keep preferences, ignored items, protected paths, and durable Item / Actions instructions.
- **Session effects:** available baseline comparisons for workloads, memory, CPU, storage, and usage, shown alongside the recorded session history.

The agent chooses what to inspect and decides whether a resource is unwanted. Trace provides an optional, limited storage-facts shortcut, not an exhaustive inventory. Measurements may be partial when a host starts late or a path cannot be read.

## Trace for macOS

`tracectl` is the source of truth; the native Mac app is a UI over it. The app is the place to manage configured projects and review their resource history. It shows project instructions and activity, session records and impact; supports project discovery and setup; and lets the user set project preferences, ignored items, and protected paths. It can also launch an agent-led review.

The app launches deep reviews through Cursor or Codex. Trace skills and lifecycle adapters also support other coding-agent hosts, with lifecycle capabilities varying by host. The coding agent performs resource investigation and proposes actions; the app itself does not move project files to Trash.

## Safety and privacy

- Trace works within configured project-work scope; it is not a general-purpose Mac cleaner.
- `record_only` projects can gather and record findings but cannot clean up resources.
- Disk cleanup needs current user consent or an exact matching standing approval. Trace rechecks identity and moves approved items to Trash, never permanently deleting them.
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

Connect a project and configure its agent hooks:

```sh
./cli/trace_runtime/scripts/tracectl init --project /path/to/project --host cursor --mode local
```

Start a coding-agent session in that project. Where supported, lifecycle hooks establish the session context. Use `/trace` in the agent to view or update project resource instructions; run `tracectl doctor` to check the installation.

## Learn more

- [Engineering guide](docs/engineering.md) — how the app, agent skills, CLI, session lifecycle, and local records fit together.
- [CLI contract](docs/cli-contract.md) — command and JSON interfaces.
- [Release gates](docs/release-gates.md) — the live-session bar a release must meet (G1–G7).

## Licence

No licence has been chosen yet and the repository is private. The licence and the date the repository goes public are open question 3 in the [PRD](docs/prd.md).
