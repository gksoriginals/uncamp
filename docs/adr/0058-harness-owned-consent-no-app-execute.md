# ADR-0058: Harness-owned consent; no app Execute Trash

- **Status:** accepted
- **Date:** 2026-11-21
- **Deciders:** Gopi
- **Related:** [ADR-0049](0049-full-plugin-enact-loop.md), [ADR-0054](0054-what-why-harness-chooses-how.md), [ADR-0057](0057-coverage-ledger-trash-risk-harness-tools.md)

## Context

Approvals for cleanup already live in the coding agent harness: ask in chat, optional exact path+fingerprint standing skip, locked Item / Actions as policy only. The Trace app still carried a parallel Actions→Execute consent path (`trashExactPath`, `RunConductor.execute`, proposal “approve it here” copy) even though Home no longer needed it as the primary loop. Two consent surfaces confuse dogfood and fight ADR-0054.

## Decision

1. **The coding harness owns consent and enact.** Ask in-session; skip-ask only for exact path + fingerprint. Tool-native cleanup stays harness-chosen how.
2. **The Trace app does not Execute Trash.** Remove app entry points that move paths to Trash. Home / Settings stay configure, Item / Actions memory, mode, ignore, and read-only receipts (including only-copy-in-Trash visibility).
3. **Proposals on Home are informational.** Copy points users to approve in the coding agent. `showsCleanupActions` is always false.
4. **Shared `TrashService` / `trash_check` remain** for policy and skill/CLI boundaries; the app UI must not call `moveToTrash`.

## Consequences

- One mental model: approve with the agent you already use.
- App README / PRD Run Execute stage are obsolete as product surfaces; M2 “selectable Execute” is superseded for Trash.
- Journal rows may still appear from historical app moves or future skill-written receipts.

## What would change it

Evidence that users without a coding session cannot recover needed cleanup, or that a thin app “open agent to enact this path” affordance is required — then add a launch/handoff, not a second Trash consent sheet.
