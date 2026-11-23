# ADR-0077: App as a CLI contract surface

- **Status:** Accepted; migration in progress
- **Date:** 23 November 2026
- **Related:** [ADR-0058](0058-harness-owned-consent-no-app-execute.md), [ADR-0074](0074-one-hook-source-and-consolidated-shared-modules.md), [ADR-0076](0076-versioned-cli-contract-and-host-onboarding.md)

## Context

The app duplicated project reads, settings writes, setup installation and agent review behavior. The CLI now has a versioned JSON contract, so keeping two independent backends risks divergent safety and resource behavior. The app still offers actions whose current implementations are not all represented by CLI commands.

## Decision

1. Keep the native app as the presentation and interaction surface; route backend actions and reads through the single `tracectl` dispatcher and versioned JSON contracts.
2. Use one small Swift CLI client. It resolves the installed CLI first, accepts `TRACECTL_PATH` as a documented fallback, applies a timeout, ignores unknown fields, and rejects unsupported contract major versions.
3. Preserve every existing user action until its CLI equivalent is implemented and checked. Maintain the action inventory in `app/README.md`; do not represent the app as fully migrated while rows remain.
4. Keep consent and cleanup enactment in the coding-agent harness as required by ADR-0058. The app must not gain Trash execution as part of the CLI migration.

## Consequences

- The totals pill reads `tracectl status --json` and project preference reads/writes use `tracectl prefs` through the shared client.
- Setup, project install/uninstall, project discovery, mode and suppression operations, item edits, review sessions, and background scheduling route through `TraceCLIClient` and the versioned CLI contract. `TraceStore` decodes `status` JSON; Swift no longer scans project roots, parses memory Markdown, writes the project index, or mirrors mode/suppression records.
- SwiftUI owns presentation, local appearance, and the app database's run history. `ActivitySummary` groups decoded contract events for display; the CLI owns the underlying Home read model.
- Each migrated action needs CLI-side behavior coverage and a Swift check that it invokes the corresponding command.
- Contract evolution remains centralized in `runtime/shared/cli_contract.py` and `docs/cli-contract.md`.

## 2026-11-23 update: queue 6 migration state

Contract 1.3 adds project discovery state, app preferences, project-scoped
status rows, item memory revisions, and headless `run start|status|cancel`.
Setup, project mode, suppression writes, item edits, run controls, and background
starts now have CLI routes. The app's agent ACP/app-server adapters and
`RunConductor` were removed; `SessionSupervisor` now polls and cancels CLI runs.

Queue 6's remaining Swift discovery and duplicate project read/write paths were
removed. The app action inventory is in `app/README.md`. Cleanup result
inspection remains informational under ADR-0058. The isolated project-only
configure/unconfigure contract test passes with `cli_contract.py` reading the
project manifest source when no host skills source marker exists. The sandbox
cannot load Xcode's SwiftUI macro plugin, so an operator Xcode build remains
necessary for final app-build verification.
