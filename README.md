# Trace

Trace helps coding agents manage resources used or created by project work: stored artifacts, active workloads and project setup that affects local resource use. Its current product is a set of portable Agent Skills and a native macOS app. The skills nudge the harness to inspect, research, decide, act with authorization and record outcomes using its own tools. The app configures projects, reads local records, and can request a scoped review. It does not monitor or enact resource actions.

Trace manages project-work resources, not general Mac clutter, system health or continuous telemetry. See the [implementation guide](docs/engineering.md) for the current code paths and data boundaries. The [PRD](docs/prd.md), [design](docs/design.md), and [ADRs](docs/adr/README.md) retain product intent and decision history; older proposals are not proof of current behavior.

## Current behavior

- Project mode is `default` or `record_only`. Both modes find, decide, and record. Session-owned workloads stop at session end unless a keep preference says otherwise. `record_only` never Trashes; `default` still requires explicit approval before a disk deletion.
- Skills and hooks work with the app closed. Hooks only enqueue cues. `tracectl drain-hooks` persists stranded cues. `tracectl brief` is the short entry point. Session end records a baseline score.
- The app reads `~/.trace/index.md` and per-project `.trace` records into a local SQLite database. It refreshes local records while active without a model call.
- App Run is a review/proposal flow. It can write coverage receipts and verified cleanup proposals; it never moves items to Trash. The coding harness owns consent and enactment.
- Linked worktrees resolve to the primary checkout for project scope. `.trace/` and Trace Application Support are not cleanup targets.

## Install and build

The app targets macOS 14 or later. Build it with Xcode and XcodeGen:

```bash
cd app
brew install xcodegen
xcodegen generate
open Trace.xcodeproj
```

To install and launch the local dogfood build, run `./scripts/install-app.sh` from the repository root after quitting Trace. The installer moves the prior exact build products and `/Applications/Trace.app` bundle to macOS Trash with fingerprint checks; other Applications paths remain protected.

To install the portable skills for a host:

```bash
./skills/install.sh --host codex
./skills/install.sh --host cursor
./skills/install.sh --host cursor --project ~/code/project
./skills/install.sh --help
```

`tracectl` lands in `~/.local/bin`. Codex runs a hook only after you set `[hooks.state."<path>:stop:0:0"] trusted_hash` in `~/.codex/config.toml`. The installer prints that and does not write the file.

Project wiring and opt-out options are documented in [skills/README.md](skills/README.md). Review installer scope before running it because it changes host or project configuration.

## Repository map

- `app/` — SwiftUI macOS app, local store, discovery, and agent session adapters.
- `skills/` — three skills, shared schemas/helpers, hooks, installer, and CLI.
- `plugins/` — host-native plugin and hook packaging.
- `evals/` — fixture evaluations and separately labeled live scenarios.
- `docs/adr/` — historical decisions, including superseded proposals.

## Contributing

Read [AGENTS.md](AGENTS.md) and [docs/agent-policy.md](docs/agent-policy.md) before changing code. Keep changes focused and update the docs that describe changed behavior. Do not weaken data-safety or compatibility contracts. Follow the repository's testing policy and report the exact checks run.

Useful checks, when applicable:

```bash
python3 -m unittest discover -s skills/shared/tests -v
python3 evals/run.py --agent skill --split test
```

Fixture evaluations are not live Cursor or Codex evaluations. See [docs/evals.md](docs/evals.md).
