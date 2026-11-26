# ADR-0028: Memory is context, not authority

- **Status:** accepted
- **Date:** 2026-11-15
- **Deciders:** Gopi

## Context

Trace uses local memories to help coding-agent skills identify storage, understand past decisions, and summarize behavior on Home. A `Kept` outcome or resource behavior note can become stale when the task or live conditions change. Treating that note as a durable rule can obstruct work the user explicitly requests.

## Decision

The user's current explicit request takes precedence over remembered preferences, outcomes, and resource behavior summaries. Memory is contextual evidence for cleanup suggestions and Home display; it is not policy, permission, prohibition, or an executable instruction. Skills and app workflows must not block, delay, or redirect requested coding/build work because of a memory note. They recheck current dependencies and use conditions. Cleanup follows the current safety boundary: exact scope, explicit user approval for the exact removal, and action-time identity/fingerprint/use verification. Research informs recommendations but is not permission. See ADR-0087.

## Consequences

Memory writers should include the conditions and time relevant to a behavior, not phrase a past outcome as a permanent rule. A current request can supersede a remembered Keep/Reuse outcome. The app may display recorded behavior but must not use it as authorization or a veto. This clarifies the advisory-memory rule in the PRD and engineering guide; it does not weaken protected-path or cleanup-safety requirements.

## What would change it

Evidence that users consistently want remembered preferences to take precedence over their current explicit instructions. Any proposal would still preserve the firm safety and consent rules.
