# ADR-0076: Versioned CLI contract and host onboarding

- **Status:** Accepted
- **Date:** 2026-11-23
- **Related:** [ADR-0014](0014-v1-install-unit.md), [ADR-0073](0073-hook-owned-session-lifecycle.md), [ADR-0074](0074-one-hook-source-and-consolidated-shared-modules.md)

## Context

The CLI and installer exposed separate interfaces, and onboarding did not report
consistent host support. UIs and automation need stable read models without
depending on human-readable output.

## Decision

`tracectl` owns init, status, doctor, and uninstall. JSON responses carry named,
versioned contracts with schemas. Host detection, rule surfaces, skill paths,
and support tiers live in one data table. Host identity and events remain
adapter inputs to the shared lifecycle. Uninstall moves host-level Trace
packages to Trash and removes tagged host rules. Project `.trace` state is
retained by default. `uninstall --purge-records --yes` explicitly moves the
supported Trace record paths to Trash; it never permanently deletes data. Host
opt-outs are persistent in Trace-owned state, with the environment variable
retained as an extra override. An install-manifest entry whose host files are
all gone is treated as a user opt-out during automatic onboarding. Documented
hook surfaces use the shared Trace hook shim; other hosts receive their
documented rule surface and next-session fallback.

## Consequences

The shell installer is a compatibility wrapper. Contract additions must remain
optional within a major version. Host capability drift is documented in the
adapter table and onboarding research; reports must distinguish detected hosts
from installed wiring. Missing session-end events use the existing
identity-checked `close_abandoned` lifecycle during SessionStart.
