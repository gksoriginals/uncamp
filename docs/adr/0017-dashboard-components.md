# ADR-0017: Use dashboard components instead of document sections

**Presentation superseded:** palette and default accordion behavior now follow [ADR-0019](0019-forest-steel-and-activity-preview.md). Retain this record as decision history.
## Context

The owner rejected heading/body blocks, helper copy, inconsistent card sizes and unused Home width. Decisions should be a checklist. The right rail should group Home, Run and Ask at the top and put Settings at the bottom. Existing design language remains required.

## Decision

Use equal-height metric tiles across available width, a compact decision checklist with selection and explicit Keep/Defer/actions, and a native activity table with aligned outcome, project, date, size and a selected-row action toolbar. What Trace did is collapsed by default; clicking its header reveals the table. Clicking a row expands its full outcome text, one row at a time. Checklist selection never executes cleanup. Preserve guarded Review, explicit Trash consent, Restore and contextual Ask. Empty components use one compact status row. Remove app-authored hover tips, accessibility hints that can appear as help, and instructional filler. Retain accessible names and necessary consent/safety disclosures.

Prism / Ink colors, SF typography, compact spacing, card borders and the right rail remain. Native table rows replace variable-height activity cards and use the remaining viewport. Sparse data is not padded with invented content. This supersedes ADR-0015's activity-card presentation and earlier Pack guidance permitting irregular card sizes or long outcome prose on Home. The underlying data, sessions, safety and journal contracts are unchanged.
