# Trace: item/action cards and editing

Owner direction, 15 November 2026; ADR-0032. Preserve the fixed Forest / Steel glow, SF typography, transparent chrome and cross-project Home hierarchy. No global Ask, History feed or raw memory browser.

Each project card shows Item / Actions. Use meaningful item/group names, not a taxonomy. Wrap each plain-language action to 2–3 lines; do not add a why column, info icon or explanation popup. Keep full instructions/caveats/history underneath; their app presentation is deferred. Edit is a visible native button per item for inline action text. Saving shows an inline loading icon while the agent reconciles full memory; it becomes a detailed-memory icon when saved. A detail button always allows reading the latest full memory locally, editing and saving it through the agent. No chat interface. Show update status and reported usage (or unavailable), with Stop available. No redundant approval ceremony for a clear instruction.

Keep project name, agent identity and reclaimed total in the header; bottom dock counts items, bytes and projects. Decisions stay in the bell, Settings at top-right, Run bottom-right. Automatic local refresh has only a small loading indicator, no popup. Do not interrupt with an explanation flow. Default 920×700, minimum 720×560; keep readable item/action columns and wrapped text at both sizes. Native safety/consent review is retained for actual cleanup; editing instructions alone does not run cleanup.

Sources: docs/adr/0032-plain-language-item-instructions.md; app/Trace/Views/HomeView.swift; app/Trace/Views/ItemEditorView.swift. Populated rendering and live editing must be checked after implementation; source alone does not verify them.

One item location appears once. Cleanup receipts remain history; repeated event ids or changing labels never justify duplicate rows. Source: owner correction and ADR-0033, 15 November 2026.
