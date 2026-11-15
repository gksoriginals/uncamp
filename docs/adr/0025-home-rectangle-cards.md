# ADR-0025: Two-column Actions cards, status dock, squarish window

- **Status:** superseded by ADR-0027 for Home information architecture and window dimensions
- **Date:** 2026-11-14
- **Deciders:** Gopi

## Context

Table-row Actions and three metric tiles left Home text-heavy. Pencil mock **Home — two-col cards** settled the dense glass card face (dogfood binary ~23:43 on 14 Nov).

## Decision

1. Actions are stacked Forest/Steel **glass cards** (`TraceGlassCard`), session-grouped. Not a table.
2. Card face: **story left** (owner `summary` only — no status titles) with `footerMeta` (`date · size · project`) at the bottom of that column; **full `ActionStepChecklist` right** (checkmark + `label shortCaption` for every step, no `+N more`). Height grows with the checklist. Consent buttons under the checklist when needed.
3. Totals (`N moved` / size `recorded` / `N setup`) float **bottom-leading** beside Ask (`HomeStatusDock`) — no panel.
4. Headers: **Trace** then **Actions** only — no count badges. Latest card by default; Show more / Show less leading under the stack.
5. Default window **520×520**; Home min **460×460**.
6. Setup uses a **vertical checklist** of the four steps.

## Consequences

The Forest/Steel glass-card language remains visual guidance. Project resource rows, their details, the bytes-reclaimed total, and the wider window follow [ADR-0027](0027-project-resource-cards.md). Session grouping and the status dock no longer define Home. Safety unchanged.

## What would change it

Evidence that a very long checklist overwhelms the card, or that the status dock is missed bottom-left.
