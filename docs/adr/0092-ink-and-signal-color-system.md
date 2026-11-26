# ADR-0092: Ink and Signal color system

- **Status:** Accepted
- **Date:** 26 November 2026
- **Related:** [PRD](../prd.md), [Design system](../../DESIGN.md), [Trace color tokens](../../app/Trace/Theme.swift), [AccentColor asset](../../app/Trace/Assets.xcassets/AccentColor.colorset/Contents.json)
- **Supersedes:** the emerald/Forest and Steel color palette in earlier design records; layout, navigation, and product behavior remain as recorded there

## Context

The prior charcoal-and-emerald palette read as dull in the running app. The owner asked to move away from the Dr Doom reference and choose a color direction suited to a local evidence and resource-lifecycle tool. The layout refinement already reduces repeated text, oversized cards, and stacked containers; it should remain visually familiar while its interaction and status colors gain clearer separation.

## Decision

Use **Ink and Signal**, a cool paper/ink foundation with cobalt interaction and independent semantic status colors.

| Role | Light | Dark |
| --- | --- | --- |
| Canvas | `#F3F5FA` | `#11141C` |
| Sidebar | `#EBEFF7` | `#151A25` |
| Surface | `#FFFFFF` | `#1B202B` |
| Elevated | `#E8ECF4` | `#252B39` |
| Primary text | `#151A26` | `#F4F6FB` |
| Secondary text | `#566074` | `#ADB6C7` |
| Divider | `#D9DFEA` | `#323A49` |
| Interaction/selection | `#4259C4` | `#8FA3FF` |
| Focus accent | `#334EBB` | `#AAB8FF` |
| Verified positive (cool teal) | `#087C83` | `#55C6C9` |
| Review | `#9C650E` | `#F0B958` |
| Critical | `#B43B47` | `#FF777B` |

1. Cobalt marks controls, keyboard focus, and selected navigation. It does not mean success.
2. Cool teal is reserved for verified positive outcomes. Amber means review. Coral means critical. Each meaning remains visible in text or a glyph so color is never the only signal.
3. Keep the canvas and sidebar cool-neutral, with enough separation to orient the user without creating a second dark slab.
4. Keep resource-category colors distinguishable and subordinate to status. Do not use status colors as decoration.
5. Use paired dynamic light/dark tokens and update the asset-catalog accent so native controls agree with SwiftUI. Do not add gradients, glow, or extra glass effects.
6. Preserve the existing typography, spacing, layout, sidebar, and workflows. The palette is the change; the rest of the current UI remains recognizable.

## Consequences and checks

- The UI gains a brighter, distinct interaction color. Positive outcomes use a cooler teal that relates to cobalt without being confused with it.
- Calculated token contrast on the base canvas is approximately 15.9:1 for primary text and 5.8:1 for secondary text in light mode, and 17.0:1 and 9.0:1 in dark mode. Brand/status figures against their intended base surfaces are recorded in `DESIGN.md` acceptance evidence. These calculations guide the palette; rendered contrast still needs light/dark and Increase Contrast inspection.
- Verify selected sidebar, button labels, filters, outcome icons, and category glyphs in both appearances. Keep labels and accessible values beside color-coded states.
- This decision does not set a single fixed appearance; System, Light, and Dark continue to use their existing setting.
