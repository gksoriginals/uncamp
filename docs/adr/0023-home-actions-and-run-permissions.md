# ADR-0023: Home Actions, decision bell, and Run tool access

- **Status:** accepted
- **Date:** 2026-11-14
- **Deciders:** Gopi

## Context

Home showed Allow/Reject outside the status banner, which reflowed content under the fixed chrome. Run kept asking allow-once for each tool. Verified `cleanup_proposal` notes (for example `app/build/DerivedData`) never appeared on Home. Decide-later lived in a body accordion separate from the actual Run permission prompt. After a Run, “Project reviewed” rows lacked proposal actions.

## Decision

1. Keep permission controls inside `TraceStatusBanner` (Allow / Reject / Stop). Chrome icons stay in a fixed 48 pt top-trailing row and do not move when a banner appears.
2. For an explicit Run (Home in-place or review-sheet Reviewing), auto-allow tool permissions for that session. Agent questions still ask. Ask Trace still prompts per permission.
3. Move Decide-later to a chrome bell with badge and popover; open automatically when new items arrive. Selection still never authorizes cleanup.
4. Rename “What Trace did” to **Actions**, place it first on Home, and surface verified `cleanup_proposal` rows. After a finished Run, expand the first proposal (else the newest Actions row) and offer Review cleanup.

## Consequences

Pack guidance and the PRD desktop layout paragraph follow this Home structure. Safety, Trash consent, and never-delete rules are unchanged. Auto-allow applies only while the user-started Run owns the session.

## What would change it

Evidence that auto-allow during Run surprises users or that proposals need a separate queue from Actions.
