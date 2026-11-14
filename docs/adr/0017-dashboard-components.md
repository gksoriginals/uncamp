# ADR-0017: Use dashboard components instead of document sections

**Presentation superseded:** palette and default accordion behavior now follow [ADR-0019](0019-forest-steel-and-activity-preview.md). Retain this record as decision history.
## Context

The owner rejected heading/body blocks, helper copy, inconsistent card sizes and unused Home width. Decisions should be a checklist. The right rail should group Home, Run and Ask at the top and put Settings at the bottom. Existing design language remains required.

## Decision

This accepted dashboard direction was superseded by [ADR-0025](0025-home-rectangle-cards.md), which defines the current Actions cards. Its lasting guidance is to keep checklist selection separate from execution, require explicit Trash consent, retain contextual Ask, and avoid redundant instructional UI. The owner later removed the in-app Restore action in [ADR-0026](0026-no-in-app-restore.md).

The underlying data, sessions, safety and journal contracts are unchanged by this presentation decision.
