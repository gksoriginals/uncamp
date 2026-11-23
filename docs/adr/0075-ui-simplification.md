# ADR-0075: Simplified Home and status totals pill

- **Status:** Accepted
- **Date:** 23 November 2026
- **Deciders:** Gopi
- **Related:** [ADR-0062](0062-unified-resource-insights-panel.md), [ADR-0065](0065-home-projects-insights-settings-discoveries.md), [ADR-0067](0067-top-centered-home-navigation.md), [ADR-0068](0068-evidence-led-resource-charts.md), [ADR-0069](0069-project-attributed-impact-insights.md), [ADR-0076](0076-cli-contract-and-cross-agent-onboarding.md)

## Context

The Projects / Insights selector and the growing Insights destination add a second presentation surface to Home. The session card also displayed an empty-state message when no session existed. The stable `tracectl status --json` contract already provides aggregate outcome totals.

## Decision

Keep Home focused on the project list. Remove the Projects / Insights selector, Insights page and unused Insights model, and render no message or icon for a missing session. Add a small bottom-left pill that expands in place to show plain text labels and the `status` contract totals for sessions back to baseline, processes stopped, disk reclaimed, and average Trace tokens per session. Show `—` for the token average when there are no sessions. The pill is read-only and does not scan, monitor, or invoke an agent.

## Consequences

- The app uses the versioned CLI status contract as its source for aggregate totals.
- App navigation and charts no longer present resource observations; the observation records and their attribution limits remain available to the skills and memory contracts.
- The pill reserves additional bottom content space while expanded so it stays within the main window without covering project content.
