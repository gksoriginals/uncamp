# Component-based My Activity

**Historical implementation record.** Current UI/palette is [ADR-0019](adr/0019-forest-steel-and-activity-preview.md); prior screenshots/layout choices below are not current guidance.
Owner correction, 14 November 2026: replace document-like headings and helper paragraphs with intentional dashboard components. Preserve Prism / Ink and SF tokens. Use equal metric tiles across available width, a decision checklist with explicit actions, and a native activity table. Align Home/Run/Ask at the rail top and Settings at the bottom. Remove instructional filler and app tooltip/hint text; retain accessible names and necessary safety/provider consent.

Checklist selection only selects records; Keep/Defer remain local and Review still opens guarded cleanup. No cleanup, memory, session, or journal contract changes. Existing activity checks and Python safety tests are acceptance contracts and remain unchanged. No snapshot tests exist to rewrite.

Verify: Release build/install through the existing installer (previous outputs go to Trash); standalone activity checks; source audit for help modifiers; computer-use check of final Home, rail order, activity Ask, and a disposable decision fixture. Batch changes and push once, with one CI run. Keep empty states compact without inventing data.

Follow-up: What Trace did is collapsed by default and reveals its table only on header click. Table rows toggle the full outcome explanation, one at a time, while columns stay aligned. Use the native AppKit table row-height delegate for true per-row expansion; retain SwiftUI dashboard styling.

## Verification

- Release compile/install passed; the prior app/build products were moved to macOS Trash by the installer.
- Standalone activity acceptance checks passed. All 12 shared safety/hook checks passed; no existing tests changed or weakened.
- Computer use: equal metric tiles, full-width panels, rail Home/Run/Ask above Settings; empty and populated checklist; checkbox selection without execution; explicit bulk Defer and Keep; local Review opens with zero cleanup selected and Execute disabled.
- Activity header defaults closed, opens the native scrollable table and closes it again. Row/chevron toggles full text; opening another row closes the previous one. Native row heights grow only for the expanded row. Chevron selection is kept consistent with the toolbar.
- Native AppKit row-height support is used because this behavior needs variable-height rows inside the same table. Repeated unchanged refreshes do not reload native table content. No dependency added.
- No app help/tooltip/hint modifiers remain. Accessible names and consent/safety disclosures remain.
- Disposable fixture removed from the index and moved to Trash with pre-move allocated sizes recorded in project memory. Current Release product and reusable compiler cache retained.
- Execute/Restore were not performed on real user data; their existing safety boundary is unchanged. No paid agent started.

Final installed-build recheck: default closed; header reveals the table; row expansion updates native row selection; selected-outcome Ask opens Trace scope; outer header hides the table again. The app is left collapsed. Metrics use equal-height full-width tiles. Changes remain within the existing design language.
