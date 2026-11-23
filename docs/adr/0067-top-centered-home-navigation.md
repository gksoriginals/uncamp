# ADR-0067: Top-centered Home navigation

- **Status:** superseded by [ADR-0075](0075-ui-simplification.md)
- **Date:** 22 November 2026
- **Context:** Owner direction after reviewing the Home Projects / Insights switch
- **Supersedes:** The bottom-left placement only in [ADR-0065](0065-home-projects-insights-settings-discoveries.md)
- **Related:** [ADR-0036](0036-modal-settings-sonar-icon-and-clean-chrome.md), [ADR-0065](0065-home-projects-insights-settings-discoveries.md)

## Context

**UI history:** The top-centered Projects / Insights control is no longer present; [ADR-0075](0075-ui-simplification.md) records the current Home chrome.

Projects / Insights switches between the two full Home destinations. The owner chose the top middle so the primary navigation is more prominent. The existing bottom-left placement is no longer the desired direction.

## Decision

Place the existing Projects / Insights segmented control at the horizontal center of the top Home control row, between the window-control area and the deferred-notes / Settings group. Keep its current styling, accessibility labels, selected state, and destination behavior. Remove it from the bottom dock. Preserve the Home content's reserved top and bottom space.

## Consequences

- The primary Home destinations are more visible while remaining inside Trace's window.
- The top row now has leading window controls, centered navigation, and trailing utility controls; the centered control must fit without overlap at the default and minimum window sizes.
- Projects and Insights remain the only Home destinations; unconfigured discoveries remain in Settings.
- Source layout has been reviewed, but rendered behavior at standard and minimum window sizes remains unverified until the app is built and inspected.

## What would change it

Observed overlap or reduced usability at supported window sizes would justify revisiting the control's position or responsive layout.
