# ADR-0024: Actions session cards, latest-open, plain copy

- **Status:** accepted
- **Date:** 2026-11-14
- **Deciders:** Gopi

## Context

Home Actions listed one row per memory/journal event. A single Run produced several technical rows (review, keep, propose, setup, trash). Newest-first sorting was correct, but the open proposal often sat lower in the visible window, and Show more only grew the list. Copy came from raw agent `why` logs.

## Decision

1. Group Actions by `project.id` + `agent.session_id` into one card with chronological steps; unknown/missing session stays a solo card.
2. Default view shows only the latest card, expanded. **Show more** reveals the rest; **Show less** collapses back to the latest.
3. Card and step copy is owner-facing prose composed from structured fields (kind, path basename, proposal reason). Technical `why` logs are not shown as the primary paragraph.
4. After a Run, expand the card that contains the first proposal (else the latest card), revealing it under Show more when needed.

## Consequences

Session grouping and plain-language copy remain in force. The table-row / expand-to-logs face was replaced by glass rectangle cards in [ADR-0025](0025-home-rectangle-cards.md). Flat `ActivitySummary.items` remain for metrics. Memory-writer `why` should stay plain-language for owners. Safety and Trash consent are unchanged.

## What would change it

Evidence that session grouping hides unrelated work, or that owners need every raw log line on Home.
