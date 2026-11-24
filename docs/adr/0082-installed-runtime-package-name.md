# ADR-0082: Install runtime as `trace_runtime`

- **Status:** Accepted
- **Date:** 2026-11-24
- **Deciders:** Gopi
- **Supersedes:** the installed directory naming in ADR-0081

## Context

The canonical Python source is `cli/trace_runtime/`, but installers previously
placed it under `trace-shared/trace_runtime/`. The outer name suggested a
second skill or generic shared-code layer, and the nested directory repeated
the package identity. The product is unreleased and the install layout can be
replaced without migration support.

## Decision

Install runtime package files directly under `trace_runtime/` beside the
selected skill directories. Place helper scripts in `trace_runtime/scripts/`,
agent rule text in `trace_runtime/agent-rules/`, and the install manifest in
`trace_runtime/INSTALL-MANIFEST.json`. Hooks and helper scripts import the
Python package from its parent skills directory. The source remains
`cli/trace_runtime/`; `tracectl` remains the installer and configuration owner.

## Consequences

- The installed package name matches the import package and canonical source.
- There is no separate installed `trace-shared` bundle or nested
  `trace_runtime/trace_runtime/` directory.
- Existing unreleased host and project installs must be replaced using the
  current installer; old-layout compatibility is not provided.

## What would change it

A supported host that requires a different package name or location, while
retaining the same single-package and single-installer architecture.
