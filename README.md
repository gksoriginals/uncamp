# Trace

**Storage hygiene for coding projects, built into the coding agents that create the storage.** Trace pairs three portable Agent Skills with a native macOS app for project setup, local memory, and review.

Project work leaves build outputs, environments, dependencies, worktrees, containers, models, and data behind. A folder's age or size cannot tell you whether it is still used or safe to remove. Trace captures why these resources exist while work is happening, then keeps each project's instructions and history available for future sessions. Cleanup stays conservative: items go to macOS Trash, never permanent deletion, and require explicit approval.

> Trace is an actively developed local dogfood project. It currently targets macOS 14+ and Cursor/Codex first. The project name is provisional; see [PRD](docs/prd.md) before treating it as a public product name.

## The app

Home lists tracked projects and their **Item / Actions**: concise instructions that say what to do with each resource. The detailed memory behind an action remains available from the row. The app refreshes local project memory automatically; it does not need a model call to display Home. Project discovery is lightweight and identifies repositories and coding agents; the coding agent handles real resource inspection during project work.

![Trace Home showing tracked projects and their item actions](docs/screenshots/home-tracked.jpg)

Use **Unconfigured** to review detected repositories. Configure a project for the agents you use, or dismiss it from the list. Configuration installs Trace guidance for selected agents; their first project session inspects actual resources and records project-specific memory.

![Trace Home showing discovered repositories and detected coding agents](docs/screenshots/home-discovered.jpg)

Settings let you choose System, Light, or Dark appearance; manage installed agents and the three skills; choose a default agent for discovery and basic Trace tasks; set project scope, protected paths, and memory retention; and control notifications and background review. Project work is managed by the agents detected and selected for each project.

![Trace settings for appearance, agents, project scope, guardrails and notifications](docs/screenshots/settings.jpg)

## Install

### Native app

Requirements: macOS 14+, Xcode, and [XcodeGen](https://github.com/yonaskolb/XcodeGen).

```bash
cd app
brew install xcodegen  # once
xcodegen generate
open Trace.xcodeproj
```

Run the `Trace` scheme in Xcode. For local dogfood installation, the repository provides `app/scripts/install-app.sh`; inspect that script and its effects before using it on your Mac. App packaging details are in [app/README.md](app/README.md).

### Agent Skills

Python 3 is required for shared skill scripts. Install the skills for the current host:

```bash
./skills/install.sh --host codex
./skills/install.sh --host cursor
```

In the app, configure a project and select its coding agents to install project guidance and enqueue-only hooks. You can also scope the installer directly:

```bash
./skills/install.sh --project ~/code/my-project
./skills/install.sh --opt-out --project ~/code/my-project
./skills/install.sh --uninstall --project ~/code/my-project
```

Review `./skills/install.sh --help` for current options. Installation changes host/project configuration, so review the scope first. Hooks only enqueue hints; they do not inspect or clean files. See [skills/README.md](skills/README.md).

## How it works

- **Hygienic setup** helps avoid unnecessary copies and unmanaged installs, and records setup decisions.
- **Session-end cleanup** uses the coding session's context to review temporary leftovers and record outcomes.
- **Memory writer** maintains each project's plain-language item instructions and revision history.
- **Trace.app** reads local project records, provides project discovery and settings, and lets you review or revise instructions with a selected coding agent.

The app stores its own database locally. Project memory lives under each project's `.trace/` directory; the shared project index is under `~/.trace/`. Trace does not scrape credential files. Invoking an external coding agent can send minimized task scope to that provider; local memory stays on this Mac. See [PRD](docs/prd.md) and [engineering direction](docs/engineering.md) for the product and data contracts.

## Contribute

Contributions should preserve the product boundary: Trace manages storage created by project work and coding agents, not general Mac cleanup. Start with [AGENTS.md](AGENTS.md), [PRD](docs/prd.md), and [testing policy](docs/agent-policy.md). For skills, read [skills/README.md](skills/README.md) and the relevant skill's `SKILL.md`. For app work, read [app/README.md](app/README.md).

When behavior changes, update the PRD and add a decision record for architectural pivots. Follow the safety contract: never delete permanently, respect protected paths, recheck item identity before an approved action, and never remove anything without explicit user approval. Keep changes focused and include the evidence required by the testing policy.

Useful local checks (choose those relevant to your change):

```bash
python3 -m unittest discover -s skills/shared/tests -v
python3 evals/run.py --agent skill --split test
```

The skill eval suite exercises local fixtures. It is not a live Cursor or Codex model evaluation. See [Evals](docs/evals.md).

## Decision records

The [ADR index](docs/adr/README.md) is a historical register of pivots, including superseded decisions; it is not a list of pending reviews or a second implementation plan. The PRD and firm rules in [engineering.md](docs/engineering.md) describe current requirements. Each ADR should state its status and link the decision it supersedes. No ADR is currently awaiting review.

## Project documents

- [Product requirements](docs/prd.md)
- [Engineering direction and safety rules](docs/engineering.md)
- [Agent and testing policy](AGENTS.md) · [testing details](docs/agent-policy.md)
- [Decision records](docs/adr/README.md)
- [Skills](skills/README.md)
- [App build notes](app/README.md)
