# ADR-0034: Project discovery and retiring the Run button

- **Status:** accepted
- **Date:** 2026-11-15
- **Deciders:** Gopi, Antigravity

## Context

Trace originally featured a "Run" button in the bottom dock and a multi-step "Review cleanup" modal sheet (`RunView`). In real developer workflows, actual storage lifecycle decisions, hygienic setup, and trash cleanups are governed by coding agent skills during active programming sessions. An app-level "Run" button outside the developer's coding harness attempted to invent or simulate cleanup actions without active context.

Furthermore, developers needed an effortless way to discover which projects on their machine generate heavy build and cache footprints (`node_modules`, `target`, `.next`, `DerivedData`, `.venv`, etc.) that are not yet protected by Trace.

## Decision

1. **Retire the Run button and Run modal sheet:**
   - Remove the `Run` button from the bottom dock and eliminate the modal `RunView` review flow.
   - Replace the bottom dock button with a **Scan for projects / Refresh** button (`arrow.clockwise`).

2. **Introduce In-App Project Discovery:**
   - The coding agent / discovery scanner inspects developer workspace roots for repositories with heavy storage footprints.
   - Discovered candidate projects that are not yet tracked appear directly on the Home canvas as **DiscoveredProjectCard**s.
   - Each card displays the project name, detected technology stack badge, estimated storage impact, and toggleable checklist of detected resource types.

3. **In-Place Card Transition (Zero Popups):**
   - Clicking **Configure Trace** on a discovered card registers the project, sets up `.trace/memory/` with plain-language item instructions for the detected resources, and installs the Trace rules and hooks.
   - The card transforms seamlessly in-place from a candidate card into an active **ProjectItemsCard** right on the Home canvas.
   - The user can also dismiss a candidate project card with **Dismiss**.

4. **Lifecycle Hooks & Auto-Scan:**
   - Project discovery runs on initial app onboarding, on periodic background refresh, and on-demand via the Scan button.

## Consequences

- The app operates as an intelligence and discovery hub rather than a simulated batch cleaner.
- Modals, sheets, and popups are removed in favor of single-surface progressive disclosure on the Home canvas.
- Coding agents remain the authoritative source of resource lifecycle memory during actual development work.
