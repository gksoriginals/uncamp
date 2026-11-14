# Unified activity Home implementation brief

**Historical implementation record.** Current UI/palette is [ADR-0019](adr/0019-forest-steel-and-activity-preview.md); prior screenshots/layout choices below are not current guidance.
Owner-approved scope, 14 November 2026: one cross-project My Activity Home with pending decisions, cleanup outcomes and significant setup changes. No History, project detail, raw memory, or separate queue/result/recovery destinations. Project selection remains in Setup and Settings. Preserve Prism / Ink tokens, compact cards, native controls and the right icon rail. This explicitly supersedes ADR-0013's project-grid information hierarchy, not its design language.

Approach: derive presentation from local skill events and the native action journal; never turn prose or a run completion into reclaimed bytes. Keep unknown sizes explicit. Expand decisions inline; present review and cleanup results in a sheet, and Restore beside the exact cleanup. Retain existing Trash safety checks and exact-selection consent. Keep internal run records for reliability and usage without a user-facing history browser.

Verification: baseline and final Release xcodebuild in existing build/DerivedData; focused projection checks for deduplication, corrections, unknown sizes, old journal compatibility, and non-cleanup events; existing Python safety contracts; visual check of Home and Settings if computer use is available. Existing Python tests are acceptance/safety contracts and will not be changed. No UI snapshot or navigation tests exist; removed destinations are implementation details, not safety contracts.

No dependency install or live paid agent run is needed. Previous generated build products go to macOS Trash before the replacement build, as requested. Keep only the current generated product.

## Observed verification

Merged remote `c2b657f` (skills/rule/default enqueue hooks) without discarding the unified activity UI. Renumbered the local decisions to ADR-0015/0016. Preserved the remote install-unit decision.

- Baseline and merged Release builds: passed; installed `/Applications/Trace.app` and exercised it through computer use.
- Standalone Swift activity contracts: passed (legacy journals, missing sizes, duplicate/corrected notes, structured skill moves, operation deduplication, completed/no-candidate reviews).
- Shared Python contracts: 12 passed, including open-stdin hooks, opt-out, unwritable queue fallback, structured-record round trip and existing safety checks. No existing tests were weakened or removed.
- Scripted harness/installation checks: 54/54; skill-script checks: 48/48. These are deterministic checks, not live model evaluation results.
- Hook helper: 20 local process invocations, median 20.44 ms, p95 21.96 ms, max 22.61 ms on this Mac. No recursive scan, subprocess, model call or forced disk sync in the normal hook. This is not proof of live harness latency on every host/storage system.
- Computer use: final compact Home empty state, Settings project controls, Ask open/close, and a disposable decision fixture with Details, Defer, Keep, scoped Ask and local review sheet passed. Nothing selected by default; Execute disabled for empty selection. No real data was cleaned and no paid agent started. Actual end-to-end destructive execution/restore was not exercised in this UI pass.
- App-authored hover tooltip modifiers removed; accessibility names retained. Final populated activity visuals checked separately from the disposable queue fixture.

## Activity disclosure investigation

Computer use reproduced a SwiftUI accessibility-label recursion when expanding activity details. Explicit groups, a plain expansion button and a different layout did not resolve it. The alternate layout also exposed an unbounded-width launch bug; that implementation and its sizing-only checks were discarded. The final app retains the native adaptive grid and removes the redundant activity Details control. Full outcome text and contextual Ask stay on the card. Decision details remain inline and passed the disposable-fixture check. This is a product simplification around a demonstrated failure, not a claim to have fixed the underlying SwiftUI accessibility framework. No safety or data contracts were weakened.

Final recheck: native activity grid renders real recorded outcomes. The remaining activity-card Ask action opens the Trace scope and closes successfully without reproducing the removed expansion failure. Installed Release build passed again. Completed disposable UI fixture and compiled check executable moved to macOS Trash; the fixture project was removed from the index.
