# ADR-0033: One current row per item

15 November 2026. Accepted: user correction.

Current item projections use normalized absolute locations to collapse legacy identity drift. Keep the latest instruction for a location; preserve all notes and actual outcomes in history. Cleanup receipts alone never create current rows. Equal labels at different locations are not proof of identical items. The recorder rejects a second stable id for an existing location, and still rejects stale revisions. Apply the same identity projection in Swift and /trace. Explicit artifact/setup/decision/proposal legacy records remain migration context. This supersedes ADR-0032's receipt-derived fallback rows, not its history or safety contracts.

The legacy-outcome test changes because the user requires current items rather than rows for historical receipts. Replacement verification: outcome-only history yields no row; alternate IDs at one location yield one latest row; separate locations retain separate items; new duplicate identities are rejected. The shared Swift/Python fixture includes a legacy ID collision. No cleanup or consent safety expectations change.

Verification: 27 shared tests, shared Swift/Python identity fixture, activity-history checks, full stub/reference regressions and Release installation passed. Native inspection after recording fresh replacement receipts showed exactly 8 current rows, matching /trace (previous projection had 19 before the duplicate workspace was consolidated). Installed Codex/Cursor helpers were updated. No live model calls were needed.
