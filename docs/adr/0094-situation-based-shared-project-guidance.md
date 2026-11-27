# ADR-0094: Situation-based shared project guidance

- **Status:** accepted
- **Date:** 2026-11-27
- **Deciders:** Gopi
- **Related:** [ADR-0028](0028-memory-is-context-not-authority.md), [ADR-0033](0033-one-current-row-per-item.md), [ADR-0054](0054-what-why-harness-chooses-how.md), [ADR-0084](0084-project-learned-resource-lifecycle.md)
- **Supersedes:** ADR-0033's one-current-instruction-per-location projection; its normalized resource identity and one-current-resource-row requirements remain.

## Context

Trace already stores project memory under the project root and retrieves it through its agent integration. Configured coding agents can share those records, while each host has its own Trace integration. This provides cross-agent project knowledge, but current Item / Actions entries often combine resource descriptions, recommendations, conditions, evidence, observations, and outcomes in prose. The current skill retrieves the Item / Actions table rather than recommendations selected for the situation at hand. This makes Trace look like another general-purpose memory store and makes unrelated or historical detail compete for context.

Coding agents also have host-specific memory systems. Those stores are optional or host-owned and are not a reliable shared source for project guidance across agents. Trace should complement them with project-scoped operational recommendations, not mirror or synchronize their contents.

This distinction matches current host documentation: Codex treats local memories as a helpful recall layer and recommends keeping required team guidance in project files; Claude Code distinguishes authored project instructions from auto memory. Skills and plugins package workflows and tools, while MCP servers can expose separate data stores. See [Codex Memories](https://learn.chatgpt.com/docs/customization/memories), [Claude Code memory](https://code.claude.com/docs/en/memory), [Codex skills and plugins](https://learn.chatgpt.com/docs/skills-and-plugins), and the [context engineering survey](https://arxiv.org/abs/2507.13334).

## Decision

1. **Keep Trace as the shared project guidance store.** Item / Actions remains project-scoped and available to every configured agent using the same project memory. Host-specific rules, skills, and hooks remain the access and lifecycle integration for each agent. Trace does not write to, replace, or synchronize with host-native memories.

2. **Model one resource with multiple situation-specific recommendations.** Keep one current resource row per normalized resource identity/location. A resource may have multiple independently maintainable recommendations, each describing a situation and the outcome Trace recommends considering in that situation. This replaces ADR-0033's single current instruction for a location, not its normalized identity, one-row resource projection, or history requirements.

3. **Structure each recommendation around the decision cue.** Each `item_instruction` may carry a `recommendations` array. A recommendation has:
   - situation or trigger;
   - recommendation;
   - scope;
   - conditions for applicability;
   - facts that must be rechecked against current state;
   - supporting evidence identifiers and provenance.

   Keep the existing item identity, summary, context, event provenance, and revision model. Recommendation fields are structured project-specific text, not enums or executable operations. Keep resource description only when needed to identify scope, explain the recommendation, or preserve hard-to-recover project knowledge. Do not repeat facts that the agent can cheaply verify in current source or project documentation. Existing v1 records remain readable and may be migrated when they are next revised.

4. **Separate active guidance from evidence and outcomes.** Normal retrieval returns only current recommendations relevant to the task. Observations and verified actions remain separately recorded evidence and do not become recommendations or permission automatically. Keep revisions in the underlying record history, but do not surface superseded versions as active guidance. Resolve ordinary corrections by updating the current recommendation. Surface a conflict only when it remains unresolved and changes what the agent should do.

5. **Use MCP as the complete agent-facing Trace interface.** In addition to `trace_get_project_guidance`, `trace_record_project_guidance`, and `trace_record_verified_outcome`, expose project/session status, project insights and review, preferences, workload bookkeeping, and setup-change cues through goal-oriented MCP tools. Guidance writes use compare-and-swap and reject stale revisions; outcome writes are idempotent and describe actions already completed. MCP manages Trace's records and context. It does not perform resource actions or grant permission. Skills explain when to call the tools; the agent still chooses what to inspect, which recommendation applies, whether to act, and which native capability to use.

   Retrieval is a candidate search, not proof that all guidance was found. A no-match result is a search miss; the agent reasons from project files and current evidence. If MCP is unavailable, the agent reports an integration failure and does not use a Trace CLI command or another memory store as a fallback. Tool schemas validate record shape and scope without imposing a fixed resource taxonomy, action list, or reasoning sequence.

6. **Keep recommendations advisory and safety separate.** Current user direction, project mode, consent, protected-path rules, identity checks, and native lifecycle requirements remain governing constraints. A recommendation or past outcome is never authorization. Trace memory remains context, not policy, permission, prohibition, or an executable command.

## Consequences

- Trace has a distinct purpose from host-native memory: shared, scoped, evidence-backed project recommendations that can be used by different configured agents.
- Agents should retrieve only useful recommendations for the current situation instead of treating the full table or raw event history as prompt context.
- A resource can retain distinct guidance for setup, active use, task completion, and user-directed maintenance without merging those situations into one paragraph.
- Current Markdown event records remain append-only; the event envelope now supports a structured recommendation array while preserving compatibility with existing item instructions. The MCP adapter returns candidate results and leaves applicability decisions to the agent.
- `tracectl init` requires `uv` and registers the local MCP server for Cursor, Codex, and Claude Code before completing their install; configuration errors stop installation. Uninstall removes only a matching Trace-owned registration and preserves other host configuration. All agent-invoked Trace operations require MCP, including terminal clients; `tracectl` remains for the native app and installation. Host lifecycle hooks call shared runtime code directly because they execute outside MCP tool calls. Host skill bundles contain the MCP server and omit the `tracectl` executable and legacy helper wrappers; the separately installed native app/installer CLI remains available. Project installs may retain an app-facing shim. Cursor MCP uses an isolated persistent uv cache so an unrelated uv cache failure cannot prevent server startup.
- Live host-terminal evaluations verify guidance retrieval on Cursor, Codex CLI and Claude CLI, and compare-and-swap revision on all three hosts. Protocol tests cover the broader operation inventory and stdio tool calls.
- The model retains event provenance and correction history for audit while keeping normal agent context focused on the current recommendation.
- Evaluation must measure correct retrieval across multiple situations for the same resource, rejection of irrelevant or stale recommendations, cross-agent consistency from the shared store, update behavior, and context overhead.

## What would change it

Cross-host evaluations showing that MCP's discovery or reliability does not improve guidance retrieval and recording, or that its schemas suppress useful project context. In that case, retain the structured shared-guidance model and skills, and reconsider the host adapter based on measured results. Evidence that configured agents cannot reliably select the right recommendation by situation, or that maintaining a separate shared project store causes more duplication and drift than it prevents, would also reopen the memory boundary; do not solve it by copying Trace guidance into host memories without evidence that synchronization is reliable.
