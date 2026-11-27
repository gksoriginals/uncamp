# ADR-0078: Compact session state and Claude project hooks

> **Agent interface update:** Session inspection examples using `tracectl` below are superseded by [ADR-0094](0094-situation-based-shared-project-guidance.md). Use Trace MCP from agents; lifecycle hooks remain direct runtime adapters.

- **Status:** Accepted
- **Date:** 2026-11-23
- **Supersedes:** No prior decision

## Context

The nested footprint baseline made session sidecars large enough that reading session files exceeded the Trace context budget. Project-only Claude installs also lacked lifecycle hooks in local mode, and standard-mode settings were not targeted consistently.

## Decision

Store baseline marks and verbose session receipts in a compressed `.trace/state/` sidecar. Keep `.trace/sessions/<id>.json` as a compact readable summary, and expose its expanded view only through Trace CLI commands. Claude project hooks are merged into `.claude/settings.local.json` for local mode and `.claude/settings.json` for standard mode. Uninstall removes only Trace-owned commands and preserves user settings. Existing hook queue deduplication remains the duplicate-event guard.

## Consequences

The session reader transparently merges sidecar state for lifecycle operations and reads the prior JSON sidecar format during upgrade. Agent guidance routes session inspection through Trace MCP under ADR-0094. Large-home budget coverage checks both compressed state and readable session-file sizes.
