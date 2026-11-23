# ADR-0062: Project resource lifecycle and unified insights

- **Status:** accepted for resource lifecycle and evidence rules; app insights-panel presentation and navigation superseded by [ADR-0075](0075-ui-simplification.md); §3 keep/stop/defer question and §7 70% target superseded by [ADR-0070](0070-session-baseline-and-idle-mac.md)
- **Date:** 2026-11-21
- **Deciders:** Gopi
- **Related:** [ADR-0032](0032-plain-language-item-instructions.md), [ADR-0047](0047-unknown-kind-research-and-lock.md), [ADR-0049](0049-full-plugin-enact-loop.md), [ADR-0054](0054-what-why-harness-chooses-how.md), [ADR-0058](0058-harness-owned-consent-no-app-execute.md), [ADR-0059](0059-collapse-discovery-full-record-only.md)

## Context

**UI history:** The insights-panel and lower-corner resource-summary presentation below is historical. [ADR-0075](0075-ui-simplification.md) replaces it with a compact CLI-totals pill.

Trace currently focuses on storage hygiene. Project work also starts workloads and uses local setup that can waste system resources. The coding-agent harness has task context that can help explain why a workload or setup exists, who depends on it, and whether the work has ended. The harness should research setup issues, record evidence-backed Item / Actions, and ask about session-owned workloads at session end. Project code or scripts may be changed when the user authorizes the improvement and the repository's verification process is followed.

The app should make the broader evidence visible without turning Home into a general system monitor or adding separate destinations for storage, processes, setup and energy. The current lower-corner storage pill is a natural compact entry point.

## Decision

1. **Expand Trace to project-work resource hygiene.** Scope includes project-local setup, active workloads, and stored artifacts. Existing Trace plugin skills carry the work: hygienic setup investigates and improves local resource efficiency; session-end cleanup reviews eligible session-owned workloads and artifacts; the memory writer records evidence, conditions, user decisions and outcomes. The coding-agent harness researches and acts with its available capabilities.
2. **Keep the harness in control of the how.** Trace supplies desired outcomes, evidence expectations and safety constraints. The harness chooses tasks, hooks, scripts, tools and interaction surfaces available in its host. Hooks remain enqueue-only cues. The agent may change project setup/code/scripts after user authorization; it classifies development-only/shared/production reach and follows appropriate verification. Commit, push and release are separate user-controlled actions unless explicitly requested.
3. **Separate session-owned from inherited workloads.** Session-end review asks about eligible workloads started by that session in one batched harness interaction when possible. Session ownership and task completion are evidence, not stop consent. Inherited workloads require a current consumer check. Resource identity is rechecked immediately before a stop or removal.
4. **Keep one Home and one insights panel.** Existing project cards remain the single Item / Actions surface for every resource kind, storage and non-storage alike. The lower-corner reclaimed-storage pill expands in place into a rounded, near-square overlay that stays entirely within the Trace window bounds. Do not use a detached popover that can extend onto the desktop; do not add storage/resource tabs, separate resource pages, duplicate latest-action rows, a whole-Mac dashboard, or a blended health score. Lead the panel with recorded project-resource outcomes and keep reclaimed storage distinct; show task-scoped CPU, GPU, memory, temperature and battery observations as supporting context. The panel never starts a scan or model call.
5. **Make outcome claims match evidence.** “Reviewed” requires a recorded inspection outcome; “managed” requires a verified completed action; “improved” or “reduced” requires comparable evidence supporting the change, with scope and attribution stated. A current instruction, proposal or single observation is not a completed improvement. Battery charge percentage alone does not establish drain or energy saved. Do not duplicate Item / Actions or expose a latest-actions feed in the panel.
6. **Keep authorization in the harness.** The panel is read-only. Stop, cleanup and setup-change questions happen in the coding-agent harness. The existing deferred-notes bell remains for choices the user postponed. System-impact signals may be displayed only when recorded with honest scope and attribution; they do not establish abandonment or authorization.
7. **Keep measures distinct.** The 70% / zero-regrets north star remains specifically about agent-created stored artifact bytes. Workload lifecycle, setup hygiene and resource impact receive separate baseline measures.

## Consequences

- Update the PRD and design specification for project setup hygiene, active workloads, evidence-backed memory, and the unified panel.
- Extend the existing plugin skills and memory contracts rather than introducing an app-owned process manager.
- Add resource-specific stop/removal contracts only after identity, current-use checks, consent, restart/recovery and outcome recording are defined.
- Home can summarize only data already available in local project memory and receipts; it does not invent live system measurements. Structured readings follow [the task-scoped resource observation contract](../../runtime/shared/resource-observations.md).

## Supersedes

Supersedes the storage-only product pitch and the CPU/RAM-monitoring non-goal in PRD v0.2, and older design proposals that show only a storage dock or separate resource destinations. It does not supersede the harness-owned consent, memory, plugin, or safety contracts listed above.
