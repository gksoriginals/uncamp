# Trace

Trace helps coding agents and their users manage storage created by project work. Portable skills record setup decisions, review cleanup candidates, and maintain local project memory. The native macOS app reads those records and provides an automatically refreshed Item / Actions table with editable detailed instructions and an on-demand review and cleanup flow.

## Requirements

- macOS 14 or later for the native app
- Python 3 for skill scripts and evals
- Xcode and XcodeGen to build the app (`brew install xcodegen`)

## Install the skills

Install for the current agent, or scope project rules and enqueue-only hooks to a project:

```bash
./skills/install.sh
./skills/install.sh --project ~/code/my-project
./skills/install.sh --opt-out --project ~/code/my-project
./skills/install.sh --uninstall --project ~/code/my-project
```

The install includes three Agent Skills, a removable project rule, enqueue-only hooks, and harness plugin bundles. Hooks only enqueue work; they never clean files. See [the install unit decision](docs/adr/0014-v1-install-unit.md) and [Skills README](skills/README.md).

## Build and install the app

Generate the Xcode project and build locally:

```bash
cd app
xcodegen generate
open Trace.xcodeproj
```

For local dogfood installation, which builds Release and replaces `/Applications/Trace.app`:

```bash
./scripts/install-app.sh
```

To package a local DMG:

```bash
./scripts/package-dmg.sh
open build/dmg/Trace-dogfood.dmg
```

The app requires macOS 14 or later. It has no menu bar companion. See [App README](app/README.md).

## Verify

Run shared skill contract tests and the outcome eval suite:

```bash
python3 -m unittest discover -s skills/shared/tests -v
python3 evals/run.py --agent skill --split test
```

Run the standalone Activity model checks:

```bash
swiftc app/Trace/Models/Models.swift app/Trace/Models/Activity.swift app/Checks/ActivityChecks.swift -o build/activity-checks
./build/activity-checks
```

The skill eval suite uses local skill scripts and fixtures; it is not a live Cursor or Codex model evaluation. See [Evals](docs/evals.md).

## Product and engineering documents

- [Product requirements](docs/prd.md)
- [Current UI design](docs/design.md)
- [Engineering and safety rules](docs/engineering.md)
- [Decision records](docs/adr/README.md)
- [Dogfood plan](docs/dogfood-plan.md)
- [Testing policy](docs/agent-policy.md)

## Safety

Trace moves eligible filesystem items to macOS Trash and never permanently deletes them or empties Trash. Cleanup requires explicit user consent and a fresh identity and fingerprint check. Protected and uncertain items stay untouched. Trace does not provide an in-app Restore action; recovery is managed through macOS Trash.
