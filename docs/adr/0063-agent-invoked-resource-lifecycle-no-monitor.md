# ADR-0063: Agent-invoked resource lifecycle; no continuous monitor

**Status:** Accepted; §4 keep/stop/defer question superseded by [ADR-0070](0070-session-baseline-and-idle-mac.md); §5 mode authorization updated by [ADR-0087](0087-baseline-first-evidence-backed-retirement.md). No-monitor decision stands.
**Date:** 21 November 2026  
**Owners:** Trace product

## Context

Trace's project-resource direction covers setup hygiene, active workloads and stored artifacts. The existing architecture already assigns everyday work to portable skills and leaves tool choice to the coding-agent harness. The missing contract is how the skills prompt workload review and record an actual stop. A Trace-owned monitor would collect broad system data without project context and would duplicate the harness's tools.

## Decision

1. The trace-hygienic-setup, trace-session-end and trace-memory-writer skills prompt the coding-agent harness to inspect, research, decide, act and record when project work, a task boundary or an explicit request makes the work relevant. They are guidance for harness judgment, not a resource manager.
2. Do not add continuous CPU, GPU, memory, temperature, battery or process sampling; do not add a daemon, timer, LaunchAgent, polling loop or new background monitor. One-time signals may be gathered by the harness when relevant, labeled with scope and uncertainty. Hooks remain enqueue-only.
3. The harness chooses its available tools and whether an evidenced improvement is a one-time action or a user-chosen repeatable task, hook or script. Trace does not prescribe a universal resource taxonomy or lifecycle mechanism. Project setup/code changes require current authorization and the repository's appropriate verification.
4. At session end, the harness reviews only relevant workloads with evidence of session ownership or current project context. It checks consumers and exact identity, then asks a batched keep/stop/defer question when a choice is needed. Session end, age, idle time and a high resource reading never grant stop permission. Inherited or shared workloads need a current consumer check.
5. Preserve the version-1 memory envelope. Add `cleanup.outcome: stopped` for a verified workload stop, with exact runtime identity, action and evidence in the existing fields. A stop is not reclaimed storage. Keep `tool_removed` for actual tool-native removal. `record_only` permits recording only for agent-directed disk/native retirement; eligible session-owned processes still stop at SessionEnd unless kept. Under `default`, removal requires the user’s explicit yes for the exact action; current research informs the recommendation but is not permission. Recheck identity at action time (ADR-0087).
6. Trace Home remains local and read-only; it summarizes records. It does not monitor or stop resources.

## Consequences

- Update the three skill prompts, shared outcome contract, PRD and design document.
- Generic contract tests verify that a stop receipt keeps runtime identity and cannot claim reclaimed bytes. App activity may display a verified stop as a distinct outcome.
- A live harness end-to-end check is required after skill installation; fixture tests and builds do not prove that a host invokes the updated skill at session end.

## Alternatives considered

- Add a Trace process manager or live resource dashboard: rejected because it requires broad monitoring, project ownership inference and a second tool-selection layer.
- Add resource-specific shared scripts for every process/container/simulator type: rejected because the coding-agent harness already supplies tools and stacks differ. Trace keeps only general memory and safety contracts.

## Supersedes

Clarifies the project-resource intent in [ADR-0062](0062-unified-resource-insights-panel.md) and [ADR-0054](0054-what-why-harness-chooses-how.md); it does not replace their harness-owned decision and tool-choice boundaries.
