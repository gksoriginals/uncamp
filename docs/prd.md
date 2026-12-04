# Trace PRD v2 (draft)

**Status:** Draft for Gopi's review · **Owner:** Gopi · **Date:** 24 Nov 2026 (IST) · **Replaces:** docs/prd.md v0.2 (product intent only; engineering lives in docs/engineering.md) · **Name:** "Trace" is a working name; the public name is TBD.

## 1. Problem

Coding agents leave the Mac worse than they found it. On resource-heavy projects (monorepos, containers, local services), agent sessions drain the battery faster, heat the machine and crash processes. The causes are mostly invisible:

- **Leftover workloads:** dev servers, watchers, daemons (Nx, language servers), containers, simulators and subprocesses that outlive the session that started them.
- **Local setup:** project config that spawns duplicate services, polls aggressively or rebuilds more than it needs to.
- **Storage:** build output, dependency trees, shared caches (`~/.npm` and similar) and `/tmp` scratch that grow without anyone deciding they should.

Monitors show symptoms after the fact; cleaners guess from names and ages. Neither knows which session created what. The agent does, but nothing makes it clean up after itself.

## 2. Who

**Primary (known):** Gopi, running Codex, Claude Code and Cursor on a Mac across heavy projects, often unattended.

**Assumed next segment (not researched, to validate):** developers on macOS 14+ who run one or more coding agents locally on resource-heavy projects (monorepos, Docker, simulators, local models) and notice heat, battery drain or stray processes.

| Assumption | How to validate |
| --- | --- |
| Leftovers and setup waste are a frequent, felt pain beyond Gopi | Private alpha with 10–20 agent-heavy developers; count sessions that leave something behind and the "it fixed my Mac" reports |
| Users accept stop-by-default for session-owned workloads | Alpha: number of Restart and Always keep actions, and complaints about wrong stops |

No interviews, market size or user outcomes are claimed here.

## 3. Goal and metrics

**North star:** after every coding-agent session, the Mac returns to the idle baseline captured when the session started.

**Health metric:** a composite of the session's n scored readings, each comparing its own start value with its end value using that metric's tolerance. V1 has four scored readings: `processes`, `memory_bytes`, `cpu_percent`, and `disk_bytes`. Processes means eligible session-owned processes still present after cleanup; memory and CPU readings cover only the processes Trace can reliably attribute; disk measures tracked growth. Listening ports and host-wide container/simulator counts are not scored. These measurements are not an exhaustive inventory of project resources. At task completion (not on interim/status replies), the harness reviews persistent resources created or changed by the task, using project instructions, current Item / Actions, task context, and relevant primary documentation. A resource present at task start is not task-owned and remains untouched unless the user explicitly directs that exact change. Trace does not scan the whole Mac or initiate obsolete-resource reviews of unrelated baseline resources. The harness establishes exact identity, purpose, supersession, consumers, source of truth, recreation risk, and native lifecycle before retiring a resource. Research establishes a recommendation, not permission. Removal requires the user’s explicit yes for that exact action, even when evidence is complete; without that yes the resource stays untouched and is reported unresolved. The harness rechecks identity, uses the documented native lifecycle, verifies the result, and records the decision and outcome in Item / Actions. The session record’s `Back to baseline` label means only that all reliable scored readings are within tolerance; it is not an exhaustive resource claim. The harness reports identified task effects and explicitly directed pre-existing changes as restored, retired, explicitly kept, or unresolved. It may say the project returned to its idle baseline only when those effects are accounted for; unresolved or unmeasured identified effects stay visible and prevent that broader claim. Partial or missing readings are never passes. Setup cues are a separate supporting metric and do not change the baseline score.

Trace focuses cleanup on task-created or task-changed resources. It considers a pre-existing resource only when the user explicitly directs Trace to change that exact resource. Before acting, the harness verifies exact identity and scope, supersession, current and cross-project consumers, source-of-truth and recreation risk, lifecycle conditions, protections, and its documented native method. Research supports a recommendation, not permission; `default` still requires the user’s explicit yes for the exact action. `record_only` reports an explicitly directed, complete change as “Would retire,” with evidence and reason, but takes no disk or tool-managed action. If evidence is incomplete or conflicting, it leaves the item untouched and reports what remains unknown. Filesystem items go to macOS Trash, never permanent deletion; native tool cleanup uses the documented operation. Protected paths, suppressions, mode restrictions, and action-time identity/fingerprint rechecks still apply. Each review records inspected and unreviewed scope, decision basis, sources and consumers checked, exact identity, native action and verification, and any later correction or regret. Reliable numeric impact uses `resource_observation` with its native source, method, units and scope; unknown or incomparable values remain unknown. This adds no resource categories or age thresholds.

For projects with concurrent sessions, keep consumers and ownership visible in the review. `default` does not waive the explicit-yes requirement for any removal.

| Dimension | v1 | Later |
| --- | --- | --- |
| Session-owned processes and process trees remaining after cleanup | ✓ | |
| Listening ports and host-wide container/simulator counts | | |
| Memory and CPU held by remaining session-owned processes | ✓ | |
| Storage delta (project, shared caches, `/tmp`) | ✓ | |
| Heat and energy (thermal state, per-process energy) | | ✓ |

A session reads **Back to baseline** or **N off**, naming what is off. Partial readings (late start, unreadable path) are labelled partial, never passed. Trace records a partial baseline when workload bookkeeping begins after work started.

**Supporting metrics:**
- **Unprompted invocation rate:** sessions where the agent used Trace without being asked.
- **Leftovers stopped by Trace** vs leftovers that died on their own.
- **Trace token cost per session**, kept separate from the host agent's own tokens.
- **Safety:** wrong stops (target 0), keep requests missed or misread (target 0).
- **Storage reclaimed**, with Trash bytes and measured free-space change reported separately.
- **Obsolete-resource reviews:** candidate previews, supersession and reference evidence checked (including other configured-project consumers), verified outcomes, and later reversals/regrets. Report review coverage and decision/outcome rates separately; they do not alter the baseline score.
- **Measured obsolete-resource impact:** before/after footprint, recoverability, or another project-defined impact only when a native source measures it reliably. Preserve the method, units, and scope; unavailable or incomparable values remain unknown, not zero or an estimate presented as fact.

**Retired:** the 70% agent-created-storage target.

## 4. Principles

1. **The agent cleans up after itself.** Trace is invoked by coding agents through project instructions and skills. The integration has no hooks, daemon, sampler, or always-on monitor.
2. **Restore the baseline with evidence.** Task ownership is established from provenance. It controls default process stopping; it remains untouched unless the user explicitly directs Trace to change that exact resource. No age-only decisions or whole-Mac sweeps.
3. **Retire through safe native lifecycles.** Session-owned workloads stop and are recorded by default. User-approved, evidence-backed retirement may move eligible files to Trash after current safety and fingerprint checks; Trace never permanently deletes or empties Trash. Durable Trace state stays protected.
4. **Tell, don't ask.** The session-end note is short, goes through the agent and never ends in a question.
5. **Prove it.** Every session has a measured before and after and a receipt of what was stopped, kept and freed.
6. **Measured usage.** Trace's own context exposure is measured separately from host-reported usage and compared across equivalent work; neither has a hard token cap.
7. **One modular system.** Storage, workloads, setup and health are dimensions of one session. Storage behaviour stays as it is unless there's a serious bug.
8. **The harness judges, Trace supports.** The agent identifies resources and chooses project-native documented methods; Trace supplies generic safety boundaries, measurement, and shared project guidance as situation-specific recommendations. Trace has no built-in resource/action catalog and does not replace or synchronize with host-native agent memories.
9. **Local-first.** Records stay on the Mac.

## 5. Scope and non-goals

**In scope:** workloads, storage and setup created or changed by coding-agent sessions on macOS 14+; shared, situation-specific project recommendations and their evidence; per-project memory of keep preferences; onboarding supported agent hosts through their native MCP configuration; per-session health and token receipts. Additional hosts require a native MCP registration and host evaluation before Trace memory is available there.

**Non-goals:**
- Orchestrating, routing or choosing coding agents or models (Gopi, 23 Nov: does not fit Trace).
- A general system monitor, live dashboard or menu-bar meters.
- Whole-Mac cleaning (system junk, Mail, Photos, app uninstall, duplicate files).
- Whole-Mac cleaning or touching baseline resources the user has not explicitly directed Trace to change.
- Permanent deletion or emptying Trash.
- Cloud sync, accounts or telemetry.

## 6. Experience

**Install and manage Trace.** Run `python3 scripts/setup.py install` from the Trace source to configure host skills, rules and MCP. Configure each project through the Trace skill and MCP. Use the harness-native interface for project guidance and insights.

**In the agent (the main surface).** Onboarding installs skills and a one-line rule on the project instruction surface the host reads. Trace applies whenever work creates something that outlives its initiating command or materially uses CPU, memory, or disk, including incidental steps. The agent logs live workloads as it starts them. Before the final reply, the agent checks the effects of its work, verifies exact ownership and current identity, respects keeps, and uses the project's native lifecycle to stop task-owned workloads that are no longer needed. It records verified outcomes and closes any open Trace record. Pre-existing resources require an explicit user direction for that exact target. Retirement in default mode requires explicit approval for the exact action. In `record_only`, the agent reports complete, explicitly directed pre-existing changes as “Would retire”.

> Four baseline readings in tolerance · stopped 3 verified resources · restored one project service · unresolved: none · freed 1.2 GB · Trace 14k tokens

"Keep this resource running" is honoured, and remembered in project Item / Actions when the user wants a reusable project instruction. Each resource instruction has a stable identity and one or more situation-specific recommendations. Each recommendation contains `situation`, `recommendation`, `scope`, `conditions`, `rechecks`, `evidence`, and `sources`; the record has no global action or free-form rationale field. Trace does not judge which guidance is relevant: the agent reads the project's guidance catalogue (each item with its location and the situations it covers), decides which items bear on the task, fetches those in full, chooses the relevant situation using project context and current evidence, and decides how to proceed. Uncertain ownership or lifecycle is left unchanged and named in the note. When the agent records a completed action, Trace fills in what it already knows (such as a noted process's identity) rather than asking the agent to retype it, and checks the claim against the machine: a file reported moved must be in the Trash, a process reported stopped must be gone. A reusable recommendation is supported by scoped research and verified outcomes; it remains advisory. Project guidance is shared across agents with Trace MCP configured and is not copied into host-native memory. MCP is the required agent interface for all Trace project operations: status, sessions, insights, review, preferences, workload bookkeeping, setup cues and Item / Actions reads and writes. Agents do not use Trace CLI commands as a second path. If required Trace MCP tools are missing, the agent reports an integration failure. Resource actions still use the agent's native OS tools.

**Installer.** `scripts/setup.py install` and `uninstall` manage supported host integrations. Uninstall preserves project records by default. Legacy host registrations are backed up before removal, and their runtime is retired only when no registrations remain.

## 7. Supported agents

Trace MCP operations are currently registered for Cursor, Codex, and Claude Code. Cursor and Codex use the agent's native MCP configuration; Claude Code gets the MCP server inside the Trace plugin. All three run one shared runtime under `~/.trace/runtime`, which requires `uv` to build; installation fails before writing host skills or rules if it cannot be built. The same registration is intended to serve each host's desktop and terminal clients. Live terminal checks verify retrieval for all three hosts and guidance revision for all three. Other MCP-capable agents can use the server protocol, but their registration and evaluation are not yet part of Trace's supported installer. Trace operations are unavailable to an agent until its native MCP integration is configured; there is no Trace CLI fallback.

| Tier | What's installed | Agents |
| --- | --- | --- |
| 1 (release-gated) | Skills, project instructions, Trace MCP | Claude Code, Codex, Cursor |
| 1 (after alpha) | Same | Gemini CLI, Antigravity, Copilot CLI, Kiro, Goose, Amp and OpenCode (via plugin) |
| 2 | Skills and project instructions | Windsurf/Devin Desktop, Zed, Roo Code, Junie, Cursor Cloud Agents |
| 3 | Rule only | Aider |

Agents perform session-end review as part of finishing a task. Each release-gated host must demonstrably load its own instruction surface.

## 8. Release gates

G1 measures whether the agent invokes Trace unprompted in at least 90% of workload sessions per release-gated host. Neutral invocation is reported separately. G3 and G4 remain hard gates. Outside-session resources must stay untouched, and each keep request must be applied to the exact workload without a miss or misread.

See [release-gates.md](release-gates.md) for the full requirements and [skill-trigger-eval.md](skill-trigger-eval.md) for the current evidence.

## 9. Release plan

Dogfood the plugin locally before wider release. Release requires the gates in [release-gates.md](release-gates.md).

## 11. Open questions

1. Public release timing and packaging.
2. Public name (shortlist: leavenil, tarezero, hygienekit and others in trace-names.md).
3. Open-source licence and when the repo goes public (it's private, with no LICENSE).
4. Exact v1 health dimensions, their tolerances, and when heat and energy join (readable without root, but private APIs may change in macOS 27).
5. Should a session-start sweep *report* orphaned dev processes from earlier sessions, given G3 forbids stopping them?
6. How many live repeats are enough to set a reliability baseline for shared guidance? The guidance feasibility gate and host-registration lifecycle checks pass on Cursor and Codex; current live rates are smoke evidence, not broad reliability estimates.
7. Should keeping the Mac awake for an unattended run be a session dimension, released at session end?
8. How should two sessions sharing one dev server in the same project be handled?
9. How should Trace-context estimates be calibrated against per-model host token usage and actual cost where provider usage detail is available?
10. Which Tier 1 agents beyond the first three are in the alpha?
