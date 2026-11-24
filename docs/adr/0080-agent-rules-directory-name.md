# ADR-0080: Name the always-on rule source `agent-rules/`

- **Status:** Accepted
- **Date:** 2026-11-24
- **Related:** [ADR-0079](0079-canonical-source-layout.md)

## Context

The repository has portable task workflows in `skills/` and short rules that agent hosts load automatically. Calling the latter `prompts/` made them look like another kind of skill and obscured their role. The rules also have two consumers: the project installer and the CLI's host-rule installer.

## Decision

Keep task workflows in `skills/` and rename the canonical rule-text directory from `prompts/` to `agent-rules/`. Install and package those files under the matching `trace-shared/agent-rules/` path. Keep rule contents, host targets, skill invocation, and lifecycle behavior unchanged.

## Consequences

- Contributors can distinguish always-on host rules from task-specific skills by their directory names.
- Both installer paths and the install manifest use the same canonical `agent-rules/project-rule.md` source.
- Generated repository skill mirrors move the packaged rule files to `trace-shared/agent-rules/`.
- The project and CLI installers share one rule file; do not keep parallel copies for each installer.
- `prompts/` remains a generic term in eval and product documentation when referring to text sent to a model; it is no longer a source directory.
