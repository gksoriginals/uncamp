# ADR-0044: App install replaces owned paths without Trash

- **Status:** accepted
- **Date:** 2026-11-19
- **Deciders:** Gopi
- **Related:** [ADR-0014](0014-v1-install-unit.md), [ADR-0043](0043-decision-reasoning-log.md)

## Context

`scripts/install-app.sh` moved prior DerivedData products and `/Applications/Trace.app` to Trash before replace. That hid obsolete builds/apps from the Trace skills find→decide loop and duplicated cleanup outside agent judgment.

## Decision

1. Dogfood app install replaces **exact** Trace-owned paths in place (`rm -rf` that path, then copy). No Trash from the installer.
2. Finding and deciding what to do with obsolete builds/apps is the coding agent’s job when Trace skills nudge find→decide.
3. Skills host install (`scripts/install-skills.sh`) is unchanged by this ADR.

## Consequences

- Prior install products are not recoverable via Trash from this script.
- Session-end / trace-hygienic-setup must surface Builds / Apps (and related stores) when relevant.
