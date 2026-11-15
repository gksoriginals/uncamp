# ADR-0030: Automatic memory refresh without Ask

Date: 15 November 2026. Status: accepted (user request).

## Context

Trace should require little interaction. Ask made explanation depend on chat. Synchronous startup and Home-only polling provided no loading feedback and could block rendering.

## Decision

Remove Ask entry points, chat views and local/agent Ask implementations. Preserve Run and its bidirectional sessions. Automatically re-read all indexed project memory on launch/activation and every five seconds while active across destinations, skipping agent work. Read index and project files on a utility task; publish refreshed cards together. Show a small dock spinner rather than a popup or determinate progress bar, per the user's clarification. Synchronous refresh remains for existing explicit mutation paths.

## Alternatives and consequences

Rejected chat as an explanation layer, modal progress for routine fast reads, and timestamp-only catch-up which can omit old/backdated memory. Full reads need no persisted last-open cursor. Automatic reads incur no model usage and never mutate source memory or execute cleanup. Existing card reasons and review details remain the explanation surfaces. Supersedes Ask portions of ADR-0007 and later Ask chrome decisions; safety and session contracts remain.

## Verification

15 November 2026: Release xcodebuild passed using the existing DerivedData directory. Activity acceptance checks and all 14 shared Python safety tests passed. New RefreshChecks verifies pre-launch records, newly written backdated records, edited behavior actions, opt-out, cancellation and malformed-index errors against an isolated database. No existing tests were changed. Native accessibility inspection of the built app confirmed populated Home, no Ask action, and a newly appended memory correction changing the visible card on foreground activation without manual refresh or an agent call. Instantaneous spinner appearance was not captured; its visual duration remains unverified. The installed Applications bundle was not replaced.
