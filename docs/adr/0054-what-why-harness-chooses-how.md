# ADR-0054: Trace states what/why; the harness chooses how

- **Status:** accepted
- **Date:** 2026-11-21
- **Deciders:** Gopi
- **Related:** [ADR-0047](0047-unknown-kind-research-and-lock.md), [ADR-0048](0048-retire-worktree-assessor-scripts.md), [ADR-0049](0049-full-plugin-enact-loop.md), [ADR-0014](0014-v1-install-unit.md), [ADR-0071](0071-any-resource-no-hardcoded-judgment.md)

## Context

Dogfood and product shaping clarified that Trace is not Trash-only: with consent it may Trash, prune, replace, consolidate, or run tool-native steps. A further gap is **attention/cost hygiene**: coding agents often repeat the same investigation or setup, burning tokens, when a cheaper re-run would suffice. The wrong fix would be for Trace to prescribe mechanisms (“write a script”, “use hooks”, “use this tool”) or UX surfaces (“put it on the checklist”). The PRD mental model already says Trace supplies what/why and the coding agent does the work with its own capabilities; that split must cover automation, presentation, and **meaningful use of whatever the host exposes**—without Trace hardcoding a capability or UX catalog.

## Decision

1. **Trace owns what/why.** Skills nudge find→decide: surface storage and also **repeated expensive agent work** worth making cheap to re-run. Lock the outcome and policy in Item / Actions (research → lock until conflict). Safety boundaries (Trash-only moves, fingerprint recheck, never-touch, optional `record_only`) stay Trace’s. Trace-supplied content stays clear and simple when the harness surfaces it—not full memory, ADR dumps, or ceremony.
2. **The coding agent harness owns how**—including which of its capabilities to use and how to present work. It chooses from **what this host actually offers** and **how this codebase is designed**. Trace must not hardcode a mechanism list, tool menu, or UX surface (checklist vs card vs ask vs other) as product dogma.
3. **Meaningful capability use.** The Trace plugin/skills state needed outcomes and constraints; the harness decides how to apply its available capabilities in a meaningful way for that host and repo. Trace does not inventory or mandate host features beyond thin safety helpers and a reliable wake-up cue. Optional facts-only shortcuts do not become required discovery methods or exhaustive inventories ([ADR-0064](0064-harness-owned-discovery-and-resource-scope.md)).
4. **Wake-up vs enact.** Default enqueue-only hooks (ADR-0014 / ADR-0049) remain a thin **reliability cue** so session-end can drain and walk locks—not a claim that hooks are the right enact path for every item. If a host can wake reliably another way, Trace still states the needed outcome; the harness may use that path.

## Consequences

- Hygienic setup and session-end nudge repetition→cheap-re-run as a find/decide concern, then defer mechanism, capability choice, and presentation to the harness.
- No Trace script engine, scheduler product, hardcoded UX template, or coded “always use X” oracle (consistent with ADR-0048’s thin shared helpers).
- Resource identity is not a mechanism menu either. [ADR-0071](0071-any-resource-no-hardcoded-judgment.md) keeps process names, ports, cache folders, and kinds out of Trace’s judgment. The harness identifies the resource. Trace measures, checks safety, and records.
- Locked Item / Actions record the **outcome and constraints**; optional notes may mention what the harness chose, not a Trace-mandated tool or UI list.

## What would change it

Evidence that harnesses never act without an explicit Trace mechanism/UX menu, or that open-ended “choose how” causes unsafe Trash/automation without consent—then tighten examples or consent wording without Trace owning the how or the surface.
