# ADR-0081: One Trace package definition and installer

- **Status:** Accepted
- **Date:** 2026-11-24
- **Deciders:** Gopi
- **Supersedes:** the source-layout portion of [ADR-0079](0079-canonical-source-layout.md)

## Context

Trace currently spreads install inputs across skills, shared runtime code,
integration hooks, plugin manifests, hook/rule source directories, and generated
host copies. The app and CLI both participate in onboarding. This makes it hard
to tell which files define installation and risks a second installer path.

The PRD and its locked product intent remain unchanged. Refactoring may replace
unreleased interfaces and installed layouts; old-install compatibility is not
required.

## Decision

Keep canonical skill sources in `skills/` and CLI implementation in
`cli/trace_runtime/`. Define the Trace installation package and host profiles
under `plugins/trace/`; generate host-specific plugin packages and mirrors under
`build/plugins/` and host/project install locations.

`tracectl` is the sole owner of install, configure, verify, repair, and uninstall
operations. App onboarding calls the same CLI interface. The app does not write
host configuration directly. Host-specific manifests, rules, hooks, and
installation projections are inputs to the canonical package definition, not a
parallel `adapters/` source tree or installer. Reusable lifecycle behavior
belongs to the CLI. A marketplace is a package catalog, not a second installer.

No compatibility shims or migrations are required for pre-refactor CLI
contracts, persisted formats, generated layouts, or installed copies. A clean
uninstall/reinstall is acceptable. This does not authorize deleting user
project resources or Trace memory without consent.

## Consequences

- Contributors have one install definition and one install/configuration path.
- Host-specific plugin packages remain necessary outputs because hosts expose
  different manifests and capabilities.
- Skills and CLI remain canonical source areas; packages and mirrors are
  assembled from them and are not independently edited.
- App and CLI onboarding behavior must remain in sync by using the same CLI
  contract.
- The locked PRD, safety rules, harness-owned resource judgment, and install
  intent remain product constraints.

## What would change it

Evidence that the supported hosts cannot provide the PRD's required skills,
project scope, or lifecycle behavior through the canonical package and its
host profiles, or a user-approved change to the locked product contract.
