# Trace Home and app chrome

Owner revision, 14 November 2026: use one cross-project **My Activity** Home. Show cleanup outcomes and pending decisions. No History (including renamed run feeds), project detail, raw memory browser or separate queue/result/recovery destinations. Projects are selected during Setup and managed in Settings; their names are contextual labels. Keep Ask and deeper review contextual, cleanup confirmation intact, and Restore beside the exact cleanup.

Preserve the existing **design language**: Prism / Ink colors, SF typography, compact rounded cards, native grouped Settings and narrow right icon rail. Do not copy the reference screenshot's whole-Mac health, malware, cloud or speculative time-saved metrics. The earlier owner preference for project tiles/Add folder on Home is superseded by this explicit information-architecture revision, not permission to restyle the app.

Cards may vary with content; do not make them needlessly wide/tall or force empty messages into full-window cards. Empty decisions/activity are concise inline text. Summary cards occupy only useful width. No app tooltip text; preserve accessible labels on icon controls. Never fill sparse records with fake activity or automatic agent work.

Home reads locally. A completed run, selected size or prose cleanup note is not reclaimed storage. Missing evidence is distinct from a completed review with nothing to clean. Project-specific lifecycle decisions live in memory; portable skills remain general and reuse relevant receipts instead of repeating broad sweeps.

Evidence: owner corrections implemented in `docs/adr/0015-unified-activity-home.md`, `docs/adr/0016-storage-lifecycle-records.md`, `app/Trace/Views/HomeView.swift`, `app/Trace/Views/Chrome.swift` and `app/Trace/Views/SettingsView.swift`. Source reviewed. The first unified Home empty state and Settings project controls were observed in the running Release build; populated activity and decision interactions were observed; execution/restore remain unverified in this UI pass. Earlier guidance was `docs/adr/0013-preserve-layout-fix-spacing.md`.

Populated decision details, Defer, Keep, scoped Ask and local review were exercised on a disposable fixture. Recovery interaction remains visually unverified.

Activity cards show the full outcome and contextual Ask directly. Do not reintroduce redundant detail expansion without validating it on this macOS version: computer use exposed recursive SwiftUI accessibility-label resolution. The final presentation uses the native adaptive grid; the attempted custom layout was discarded.
