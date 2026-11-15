# ADR-0027: Project resource cards on Home

- **Status:** accepted
- **Date:** 2026-11-15
- **Deciders:** Gopi

## Context

Session-grouped Home cards exposed run activity in a log-like checklist. The owner wants Home to help users understand project storage, Trace's decisions, and cleanup progress without showing logs.

## Decision

Show one card per indexed project. The header contains project name, coding-agent identity and total reclaimed bytes. Under it, use a stable three-column grid: resource type, Trace behavior and why. Read the category and action labels from project memory; categories are one or two words and are not a fixed app enum. One type may have multiple behavior rows. Newest per-resource action replaces older current state; a `resource_behavior` memory record may summarize an evidence-backed type-level behavior and supersede legacy item rows for that category. Never show exact file names on the card. When grouped behaviors have different reasons, show a concise aggregate with an info button that reveals the reasons. Long reasons truncate in place and expose an info button; the card layout does not reflow. The bottom dock shows global category count, reclaimed bytes and project count. Keep the 920×700 default and 720×560 minimum. Use event-attributed agent identity, falling back to the configured agent only when attribution is absent. Detailed paths and cleanup consent remain in the project review flow.

## Consequences

Home is a current project resource overview, not a run log or session narrative. Summaries and reclaimed-byte totals are derived from existing memory events and action journals; unknown sizes remain unknown and known partial totals are marked as lower bounds. The current project memory records Build output → Replaced, as directed by the user. This is stored project behavior, not a hard-coded app rule. Other categories and actions come from their own memory records. A resource review still shows Review until an outcome is recorded. Mixed resource types and actions remain separate rows. No existing data is deleted or migrated. Shared resources must not be represented as exclusively project-owned when consumer evidence says otherwise.

## What would change it

Evidence that users need a different project grouping, more than the short resource summary on Home, or a separately measured free-space metric.
