# Trace: Home Actions, chrome, and decisions

One cross-project Trace dashboard. No History/run feed, project pages, raw memory browser or separate queue/result/recovery destinations. Projects are selected in Setup and managed in Settings; project names are context labels.

Use the **single fixed Forest / Steel glow theme**: charcoal, forest/sage accents and steel text, with static diffuse green background light. No purple. Preserve SF typography and transparent window chrome.

## Chrome (fixed)

Home / Run / Decisions (bell) / Settings top-right; Ask bottom-right. Fixed 48 pt chrome — permission buttons stay inside `TraceStatusBanner`.

**HomeStatusDock**: `N moved` / size `recorded` / `N setup` bottom-leading beside Ask — plain text, no panel.

## Actions (two-col glass cards — ADR-0025)

Stacked `TraceGlassCard` rectangles. Latest only; Show more / Show less. Headers: Trace then Actions — no count badges.

### Card face (Pencil Home — two-col cards)

- **Left:** owner summary only (no status titles). Bottom: `date · size · project`.
- **Right:** full session checklist — checkmark + `Reviewed DerivedData`-style lines for every step; no `+N more`. Height grows with the list.
- Consent buttons bottom-trailing when needed.

Default window **520×520**, min **460×460**.

## Decisions / Run

Decide-later = chrome bell. Explicit Run auto-allows tools; Ask still prompts.

Source: `docs/adr/0025-home-rectangle-cards.md`, `designs/home-actions-clean.pen`, `app/Trace/Views/HomeView.swift`, `app/Trace/Views/Chrome.swift`.
