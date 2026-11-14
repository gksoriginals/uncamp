# ADR-0019: Forest / Steel palette and activity-first Home

**Visual treatment refined by [ADR-0020](0020-ambient-green-glow.md):** static glow and a single fixed appearance replace the initial flat/two-mode treatment.

## Context

The owner asked for a subtle Doctor Doom/Doomsday color direction instead of purple, Decisions as the accordion, recent activity open by default with Show more, and removal of the technical All permitted chat dropdown. They also requested current docs and removal of obsolete Pencil files.

## Decision

- Keep the existing SF typography, compact components, rail order, no-tooltip/no-duplicate-signal rules, checklist consent behavior and native table row expansion.
- Decisions are collapsed initially and expand into the checklist. A zero count needs no duplicate message or disclosure.
- What Trace did is visible initially, showing five recent outcomes. Show more adds five local records to the scrollable table; only the selected outcome expands its full explanation. No agent call or filesystem sweep is started by pagination.
- Global chat has no scope dropdown. Contextual Ask names its actual project. Agent escalation still requires a concrete project choice and explicit scope/evidence acceptance before any outbound request; no arbitrary first-project fallback.
- Replace violet tones with Forest / Steel: charcoal and green-neutral surfaces, restrained forest/sage accents, steel text, muted brass for review and muted red for errors. Apply the same palette to native table rows/selection and light/dark modes. Use semantic tokens, not screen-level hardcoded colors.
- Remove the obsolete `.pen` designs from the repository by moving them to macOS Trash. The running app, `docs/design.md` and sourced Taste Pack are the design references.

## Research and limits

Official references checked 14 November 2026: [Disney/Marvel project profile](https://lumiere-a.akamaihd.net/v1/documents/avengers_doomsday_final_project_profile_de56a7a8.pdf) describes metallic green/silver title artwork; [D23's official Doom reveal](https://d23.com/marvel-studios-announces-the-return-of-robert-downey-jr-in-avengers-doomsday-among-other-san-diego-comic-con-highlights/) shows green clothing and metal masks. Trace's exact colors are an interface interpretation, not extracted or official Marvel brand tokens. No Marvel artwork or logo is embedded in the app.

## Supersedes

Supersedes the purple palette and activity-collapsed/decision-open presentation in ADR-0015/0017. ADR-0018's deduplication and integrated composer remain. No storage format, safety, cleanup, provider-consent or token-budget contract changes.
