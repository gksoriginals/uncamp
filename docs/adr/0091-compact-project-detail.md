# ADR-0091: Compact project detail

- **Status:** Accepted
- **Date:** 26 November 2026
- **Related:** [PRD](../prd.md), [Design system](../../DESIGN.md), [Redesign plan](../redesign-plan.md)
- **Supersedes:** the large in-content project heading/path/explanation and enclosing Item / Actions card presentation
- **Palette note:** its instruction to preserve the prior palette is superseded by [ADR-0092](0092-ink-and-signal-color-system.md)

## Context

Runtime inspection found project identity repeated in the native window title, an in-content heading, and the enclosing list card. The full filesystem path and a long project-mode explanation also occupied the main content. Item / Actions formed a single continuous list, so the outer rounded container added another visual layer without grouping separate content. The owner asked to remove these repetitions and reduce unnecessary containers while keeping the current UI recognizable.

## Decision

1. Keep the project name in the native window title as the main-window identity. Do not repeat it as a second large heading or card title.
2. Move the full project path, configured agents, current mode, and mode explanation behind a named project-info control.
3. Present Item / Actions directly on the canvas, using consistent insets, aligned columns, and quiet dividers instead of a large enclosing card.
4. Keep project administration in the existing project menu and preserve all row actions.
5. Keep mode-change and unconfiguration confirmations. Place safety and preservation explanations in those decision dialogs rather than as persistent browsing copy.
6. Keep the sidebar, Trace colors, labels, project ordering, and existing business logic.

## Consequences

- The main project surface has less repeated text and a clearer focus on Item / Actions.
- Users can still inspect exact path, configured agents, and mode details on demand.
- Safety copy stays available when the user is making the relevant decision.
- Test the info popover and list layout at narrow and wide window sizes; ensure icon-only controls have accessible names.
