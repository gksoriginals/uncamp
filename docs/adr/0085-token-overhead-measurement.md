# ADR-0085: Measure Trace context exposure relative to host usage

- **Status:** accepted
- **Date:** 2026-11-25
- **Deciders:** Gopi
- **Related:** [ADR-0002](0002-locked-product-decisions.md), [ADR-0070](0070-session-baseline-and-idle-mac.md), [ADR-0083](0083-lean-session-start.md), [ADR-0084](0084-project-learned-resource-lifecycle.md)
- **Supersedes:** the fixed 50,000-token G5 release target

## Context

G5 used a single absolute p90 threshold for every host and task. That ignores task size, while the live runner already records host usage. A fixed ceiling also conflicts with Trace's product rule: measure and show usage, do not cap it.

The two available quantities are not identical. Trace's `context_estimate` is a local proxy derived from Trace-attributed output size and estimated turns remaining. Host token totals are reported by the agent provider and may be unavailable or model-specific. OpenAI documents session and turn usage as best-effort and potentially delayed; its input totals include cached tokens and output totals include reasoning tokens. Anthropic's Claude Code documentation explains that each turn includes conversation history and project context, and that usage is metered differently for an included plan versus API-key billing. Neither provider's token total alone is a universal dollar-cost figure.

## Decision

1. Remove the universal 50,000-token pass/fail ceiling from G5.
2. Report Trace direct and context estimates (p50, p90, max) separately from host-reported total token use (p50, p90).
3. When both readings exist for a session, calculate `context_estimate / host_total_tokens * 100`. Label this **Trace context exposure share**. Report p50/p90 and sample coverage by host and task scenario; never combine host ratios.
4. Treat the ratio as a scale-normalized diagnostic, not an exact marginal-token count, a causal attribution, or a billing-cost share. The current Trace numerator remains an estimate; host totals vary by model, tokenization, caching, and usage availability.
5. A missing host reading is unknown: exclude it from ratios, show its count, and never use zero. G5 requires a Trace estimate for every measured session; it reports host-usage coverage without failing a host that cannot supply usage.
6. Do not set a new ratio ceiling from this small live sample. Use repeated, scenario-matched results to assess changes. For a claim about actual cost, require model-specific input/output/cache usage and pricing; for causal marginal overhead, compare equivalent paired tasks with and without Trace and verify task outcomes remain comparable.

## Evidence and research

- **Corrected live batches (2026-11-25, 10 sessions per host, two repeats).** After excluding mixed Trace/project shell output from Trace attribution, Codex reported context p50 7,131 and p90 14,066; host-token p50 318,345 and p90 376,294; paired exposure-share p50 2.42% and p90 3.60%. Claude reported context p50 5,665 and p90 8,864; host-token p50 344,235 and p90 462,951; paired exposure-share p50 1.60% and p90 1.91%. Each host had 10/10 Trace and host usage measurements. These are small, scenario-specific diagnostics, not universal limits.
- **Superseded preliminary estimates.** Earlier figures of Codex p90 61,827 / 17.8% and Claude p90 19,233 / 5.0% used a transcript estimator that attributed a combined shell tool's entire output to Trace whenever any Trace path appeared in the command. Those figures are not comparable and are not used as evidence. The estimator now excludes mixed-command output and keeps exact metered `tracectl` receipts as a lower bound; a regression test covers this case.
- [OpenAI Agents API observability](https://developers.openai.com/api/docs/guides/agents-api/observability) says input tokens include system/developer instructions, tool definitions, history, user input, and tool results; cached tokens are included in input, reasoning tokens in output, and session/turn usage is best-effort and can be null or change.
- [OpenAI prompt caching guidance](https://developers.openai.com/api/docs/guides/prompt-caching) recommends tracking cached and cache-write tokens, input counts, latency, and realized cost; a cached-token ratio alone is not total savings.
- [Anthropic's Claude Code usage guidance](https://support.claude.com/en/articles/14552983-models-usage-and-limits-in-claude-code) distinguishes included-plan usage from per-token API billing and explains that conversation history and project context are sent on each turn.

## Consequences

- The live evaluator reports host-normalized context exposure and retains absolute values for trend analysis; G5 no longer rejects a run solely because it exceeds a universal token count.
- A lower ratio does not automatically mean lower absolute Trace exposure, so both measures remain visible.
- Cost claims require richer provider usage and pricing inputs than the current cross-host local record supplies.

## What would change it

Evidence from a larger, scenario-matched sample that a stable relative target is useful, or provider-level cost data sufficient to calculate a comparable Trace-attributable monetary cost across the supported hosts.
