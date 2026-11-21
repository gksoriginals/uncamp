# ADR-0061: Trash the managed Trace app during updates

- **Status:** accepted
- **Date:** 2026-11-21
- **Deciders:** Gopi
- **Supersedes:** the no-Trash install behavior in [ADR-0044](0044-install-app-no-trash.md)
- **Related:** [ADR-0051](0051-shared-trash-policy-and-host-plugins.md), [ADR-0053](0053-find-rescue-consent-space-fingerprints.md)

## Context

The shared never-delete policy protected all paths under `/Applications`, which also blocked replacing Trace's own managed `/Applications/Trace.app` bundle. Replacing that bundle by permanent deletion would violate Trace's Trash-only safety rule. The user clarified that a superseded Trace app should go to Trash when a new version is installed.

## Decision

1. Keep `/Applications` protected generally. Allow only the exact `/Applications/Trace.app` bundle root through the shared never-delete check so the installer can move the prior bundle to macOS Trash.
2. Keep all other applications and every path inside the Trace bundle protected by the never-delete rule.
3. `scripts/install-app.sh` moves the exact existing build Products directory and installed Trace bundle to Trash through the fingerprint-rechecking installer helper, then builds, copies, and launches the new version.
4. The installer runs only after the user has approved the update and Trace is no longer running. It does not empty Trash.

## Consequences

- A prior Trace app bundle remains recoverable in macOS Trash after an update.
- Other `/Applications` paths remain protected; this is not a general app-uninstall permission.
- The Python shared policy and Swift fallback must keep the exact-path exception aligned.
- [ADR-0044](0044-install-app-no-trash.md) remains historical context; its in-place `rm` replacement behavior is retired.
