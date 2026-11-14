# Unified activity Home implementation brief

Owner-approved scope, 14 November 2026: one cross-project My Activity Home with pending decisions, cleanup outcomes and significant setup changes. No History, project detail, raw memory, or separate queue/result/recovery destinations. Project selection remains in Setup and Settings. Preserve Prism / Ink tokens, compact cards, native controls and the right icon rail. This explicitly supersedes ADR-0013's project-grid information hierarchy, not its design language.

Approach: derive presentation from local skill events and the native action journal; never turn prose or a run completion into reclaimed bytes. Keep unknown sizes explicit. Expand decisions inline; present review and cleanup results in a sheet, and Restore beside the exact cleanup. Retain existing Trash safety checks and exact-selection consent. Keep internal run records for reliability and usage without a user-facing history browser.

Verification: baseline and final Release xcodebuild in existing build/DerivedData; focused projection checks for deduplication, corrections, unknown sizes, old journal compatibility, and non-cleanup events; existing Python safety contracts; visual check of Home and Settings if computer use is available. Existing Python tests are acceptance/safety contracts and will not be changed. No UI snapshot or navigation tests exist; removed destinations are implementation details, not safety contracts.

No dependency install or live paid agent run is needed. Previous generated build products go to macOS Trash before the replacement build, as requested. Keep only the current generated product.
