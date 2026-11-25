# ADR-0086: Give each tracked project a direct sidebar destination

- **Status:** accepted
- **Date:** 2026-11-25
- **Deciders:** Gopi
- **Related:** [PRD](../prd.md), [macOS design direction](../../DESIGN.md), [redesign plan](../redesign-plan.md)

## Context

The PRD makes Insights the first view and describes Projects as the operational surface. A separate aggregate Projects destination duplicated project context before users could reach a project's Item / Actions. The owner approved removing that overview and asked for project-specific destinations.

## Decision

Keep Insights as the only aggregate destination. Put each tracked project directly under a Projects sidebar section, and open its existing project details and actions from that row. Add matching per-project commands to Navigate. Do not introduce a second tab strip or a menu bar companion; the app remains a standard macOS window with a native sidebar.

## Consequences

Projects become one step away from the main window, and project selection remains visible while users inspect its resources. The sidebar grows with the tracked project count, so standard sidebar scrolling and collapse behavior matter. Project cards and actions remain backed by existing models and `tracectl`; no project data or CLI contract changes.

## What would change it

Usability evidence that a growing project list is materially harder to navigate than a searchable aggregate view, or a revised PRD that makes cross-project project management a first-class workflow.
