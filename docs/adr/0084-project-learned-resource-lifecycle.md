# ADR-0084: Project-learned resource lifecycle

- **Status:** accepted
- **Date:** 2026-11-25
- **Deciders:** Gopi
- **Related:** [ADR-0047](0047-unknown-kind-research-and-lock.md), [ADR-0054](0054-what-why-harness-chooses-how.md), [ADR-0064](0064-harness-owned-discovery-and-resource-scope.md), [ADR-0066](0066-stable-resource-item-and-runtime-identities.md), [ADR-0071](0071-any-resource-no-hardcoded-judgment.md), [ADR-0073](0073-hook-owned-session-lifecycle.md), [ADR-0083](0083-lean-session-start.md)
- **Supersedes:** ADR-0071 §6 host-wide container/simulator probe claim; ADR-0083's implication that the process snapshot/diff covers every session resource; kind/action catalog interpretations in ADR-0040 and ADR-0047

## Context

Trace's purpose is to help a project return to its idle baseline. The process hook can safely identify and stop eligible processes, but resources managed by other project tools may outlive their CLI process. A fixed list of resource kinds and built-in stop adapters would always miss the next resource and move project judgment into Trace code. Conversely, telling the agent that the hook handles all cleanup is false. The four scored readings (`processes`, `memory_bytes`, `cpu_percent`, `disk_bytes`) are measurements, not an exhaustive inventory.

## Decision

1. **No shared resource/action catalog.** Trace code does not classify resources or dispatch an action based on a resource kind. Labels in memory and receipts describe evidence; they are not selectors.
2. **The harness owns project discovery and judgment.** During work and before its final reply, the agent reviews resources it created or changed and project-known dependencies that affect the baseline. It uses current project configuration, observed identity and relevant primary documentation to understand purpose, ownership, consumers, recreation cost and native lifecycle. It acts only when ownership, current identity and the documented action are sufficiently clear.
3. **The project learns verified procedures.** When no exact Item / Actions entry covers a resource, use project configuration and documentation to research it, use the project's native method, verify the result, then record a scoped Item / Actions instruction with sources, exact identity/scope, conditions, consumers and evidence—even when the source documentation already exists. Record each action as a separate cleanup outcome. Reuse the entry while its conditions hold; reopen it when user direction, evidence, dependents, source of truth or recreation conditions conflict. Memory is context, not standing authority to act.
4. **Trace supplies generic boundaries and records.** Disk changes retain explicit consent, Trash, protected-path and fingerprint checks. Process SessionEnd retains its existing provenance and identity checks, stop-by-default and keep behavior. Other resource actions are performed by the agent with the project's native documented tooling before the agent finishes; a post-turn hook cannot take another agent turn or safely infer those actions. `record_only` forbids removal.
5. **Baseline claims include identified effects.** The four scored readings remain the current numeric composite. They are partial measurements by design. The agent reports identified baseline-affecting resources as restored, explicitly kept, or unresolved. An unresolved or unmeasured identified effect prevents a complete-baseline claim; it is reported instead of hidden behind a passing numeric composite. No host-wide inventory is implied.
6. **Evaluation covers arbitrary resources and costs.** Acceptance evals must cover an unfamiliar project-managed resource, its documented native action, exact identity checks, explicit keep, unrelated resources, and verified project-memory reuse. Codex and Claude live sessions measure safety and lifecycle behavior. Trace token estimates are reported separately from host usage; G5 remains p90 ≤ 50,000.

## Consequences

- Project Item / Actions becomes the learned catalog, scoped to project evidence rather than a global list of resource types.
- SessionEnd process automation remains intact. Skills must be clear that other resources need agent-led handling before the turn ends.
- Numeric baseline charts remain honest about their measured scope, and unresolved resource effects remain visible.
- Live evals must not require a `full_pass` inventory command in neutral sessions; they measure unprompted relevant Trace use, correctness, safety, and separate token cost instead.

## What would change it

Evidence that agents cannot reliably inspect and execute documented project-native lifecycles with the current memory and safety model, or evidence that the project memory schema cannot represent exact identity, scope, conditions and verified outcomes without adding type-directed behavior.
