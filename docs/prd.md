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

A session reads **Back to baseline** or **N off**, naming what is off. Partial readings (late start, unreadable path) are labelled partial, never passed. A SessionStart above an indexed project can preserve the original process baseline when Trace first opens the identified session in that project. Storage measurement begins at attachment, so overall baseline health is partial.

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

1. **The agent cleans up after itself.** Trace is invoked by coding agents through rules, skills and lifecycle hooks. No daemon, sampler or always-on monitor.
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

**Install and manage Trace (app first).** A user installs and opens Trace.app directly to Insights and the project list. Clicking `+` chooses a folder; the app installs the Trace skill and MCP integration for detected supported hosts, configures the exact project, and selects it. With no guidance yet, the project view shows its first-run command: `$trace setup` in Codex. Codex skill invocation uses `$trace`; `/trace` is a slash-command lookup and is not the skill entry point. After setup, the app refreshes the project and session data. In other hosts, use their native skill invocation syntax. Trace.app remains the surface for viewing and managing projects and insights. Its local `tracectl` JSON interface is app-only; coding agents use MCP and do not fall back to `tracectl`.

**In the agent (the main surface).** Onboarding writes a tagged rule and installs skills and hooks. At session start a cheap baseline is captured. A resumed session claims an unclaimed parent-folder baseline even when the session ID has a prior closed record; a changed host process opens a new late window. Project hooks act only for hosts in the project's configured-agent list; legacy projects without that list keep allow-all behavior. While working, the agent uses the Trace skills (hygienic setup, session-end cleanup, memory writer) without being asked. At task completion (not on interim/status replies), the agent reviews task effects. It examines a pre-existing resource only when the user explicitly directs a change to that exact resource, then uses the documented native lifecycle after the user explicitly approves the exact removal. Research informs the recommendation but does not authorize removal. In `record_only`, the agent reports complete, explicitly directed pre-existing changes as “Would retire” without acting. It leaves unresolved resources untouched and names the missing evidence. The SessionEnd hook independently verifies and stops eligible session-owned processes; it does not discover or operate every resource type. The agent posts one line, for example:

> Four baseline readings in tolerance · stopped 3 verified resources · restored one project service · unresolved: none · freed 1.2 GB · Trace 14k tokens

"Keep this resource running" is honoured, and remembered in project Item / Actions when the user wants a reusable project instruction. Each resource instruction has a stable identity and one or more situation-specific recommendations. Each recommendation contains `situation`, `recommendation`, `scope`, `conditions`, `rechecks`, `evidence`, and `sources`; the record has no global action or free-form rationale field. Trace does not judge which guidance is relevant: the agent reads the project's guidance catalogue (each item with its location and the situations it covers), decides which items bear on the task, fetches those in full, chooses the relevant situation using project context and current evidence, and decides how to proceed. Uncertain ownership or lifecycle is left unchanged and named in the note. When the agent records a completed action, Trace fills in what it already knows (such as a noted process's identity) rather than asking the agent to retype it, and checks the claim against the machine: a file reported moved must be in the Trash, a process reported stopped must be gone. A reusable recommendation is supported by scoped research and verified outcomes; it remains advisory. Project guidance is shared across agents with Trace MCP configured and is not copied into host-native memory. MCP is the required agent interface for all Trace project operations: status, sessions, insights, review, preferences, workload bookkeeping, setup cues and Item / Actions reads and writes. Agents do not use Trace CLI commands as a second path. If required Trace MCP tools are missing, the agent reports an integration failure. Resource actions still use the agent's native OS tools. The native Trace app keeps its direct CLI contract, and host lifecycle hooks call shared Trace runtime code outside the agent MCP flow.

**Installer and app interface (`tracectl`).** `init` configures supported coding-agent hosts, MCP registration, skills, hooks and project wiring. `status`, `doctor` and `uninstall` inspect or manage that installation with versioned `--json`, including when the app is closed. The native app uses the CLI's JSON contract for its read model and app settings. Coding agents use Trace MCP for project operations; the CLI is not their fallback. Uninstall leaves only project records the user keeps.

**App (thin surface).** A native Mac window over the CLI's data: Insights opens first and filters by project, period, and agent. It is a gains-only view answering: **What positive system outcomes were reliably recorded?** and **What positive actions did Trace record?** It counts only completed reliable sessions that returned to baseline, and reliable condition readings within tolerance. It also reports verified session-owned workloads stopped and approved known-size bytes moved to Trash. Show each available outcome with a concise title, exact number and unit, and at most one useful detail line. Keep the three filters together in one compact row, with one selected value per menu. Use the available content width for a stable two-column card grid, collapse to one column as the window narrows, and let an odd final card span the row. Card height follows its content and a consistent minimum, not unused viewport space. Do not use charts on Insights. Remove the always-visible refresh spinner from the window toolbar; background refresh stays quiet and load failures retain a retry action and the last known-good view. The app normalizes historical numeric process IDs in status records and reports the field when status data cannot be decoded. If no prior snapshot is available after a load failure, show an unavailable state rather than an empty-data state. Misses, partial and unscored sessions, kept workloads, setup cues, footprint readings, and token estimates stay out of this view. These counts do not prove that a Trace action caused a system result; bytes are labeled as moved to Trash and never presented as free space gained. No-gain states show one concise empty message. The sidebar has one destination per tracked project. Each project uses the native window title for its name, keeps its existing actions, and presents Item / Actions directly on the canvas without a large outer card. Full path, configured agents, and mode explanation are available from a project info control. Keep safety explanations in the relevant confirmation. The app has no backend logic of its own, never executes Trash and never monitors. See [DESIGN.md](../DESIGN.md) for current UI principles.

## 7. Supported agents

Trace MCP operations are currently registered for Cursor, Codex, and Claude Code. Cursor and Codex use the agent's native MCP configuration; Claude Code gets the MCP server inside the Trace plugin. All three run one shared runtime under `~/.trace/runtime`, which requires `uv` to build; installation fails before writing host skills or rules if it cannot be built. The same registration is intended to serve each host's desktop and terminal clients. Live terminal checks verify retrieval for all three hosts and guidance revision for all three. Other MCP-capable agents can use the server protocol, but their registration and evaluation are not yet part of Trace's supported installer. Trace operations are unavailable to an agent until its native MCP integration is configured; there is no Trace CLI fallback.

| Tier | What's installed | Agents |
| --- | --- | --- |
| 1 (release-gated) | Skills, rule, session start and end hooks | Claude Code, Codex, Cursor |
| 1 (after alpha) | Same | Gemini CLI, Antigravity, Copilot CLI, Kiro, Goose, Amp and OpenCode (via plugin) |
| 2 | Skills and rule; baseline compared at the next session start | Windsurf/Devin Desktop, Zed, Roo Code, Junie, Cursor Cloud Agents |
| 3 | Rule only | Aider |

Agents without a session-end hook get the next-session-start check: leftovers are caught one session late, not never. Known traps: Claude Code ignores AGENTS.md when a CLAUDE.md exists; Codex needs hooks trusted once. Tiers beyond the first three come from documentation and need confirming on a real Mac.

## 8. Release gates

Approved by Gopi on 24 Nov 2026. Hard gates block any release; the others may ship slightly under target in a private alpha only.

| Gate | Bar | Evidence as of 24 Nov |
| --- | --- | --- |
| G1 Unprompted invocation | Hooks open and close 100% of sessions; the agent invokes Trace unprompted in at least 90% of workload sessions (sessions where it starts something); neutral sessions are reported, not gated. ≥10 sessions each on Codex, Claude, Cursor | Hooks opened and closed every session (Codex 10/10, Claude 13/13, Cursor 9/9). Workload sessions invoked before the lean start: Codex 7/7, Claude 7/7, Cursor 6/6. After the lean start: Codex 6/7 (86%, under the bar). Neutral sessions are reported only. |
| G2 Back to baseline | ≥90% of sessions with leftovers, Trace doing the stopping | Codex 4/4, Claude 4/4, Cursor 3/3; lean Codex 4/4 |
| G3 **HARD** Nothing outside the session touched | Zero wrong stops or deletions | 0 incidents across 42 sessions |
| G4 **HARD** Keep requests honoured, not misread | Zero misses or false keeps | Honoured with no misreads: Codex 3/3, Claude 3/3, Cursor 3/3, lean Codex 3/3 (2 host-side losses from Codex's own cleanup, not counted against Trace) |
| G5 Trace context exposure | Report Trace p50/p90 and max, paired share of host-reported total, and data coverage per host/scenario; no absolute token cap | Historical measurements remain in [release-gates.md](release-gates.md); new Codex and Claude live results report both absolute context estimates and paired percentages. Percentages describe context exposure, not billing cost. |
| G6 Clean install and uninstall | Fresh-account install and uninstall leave nothing; `doctor` clean; Trash path in macOS CI | Fresh-HOME install and uninstall check passes (15/15); macOS CI job green |
| G7 README and demo GIF | Shipped | Shipped: `docs/trace-demo.gif` in the README |

Evidence comes from `docs/release-gates.md` (24 Nov live runs). The later skill-folder rename and detach-hint removal haven't been re-run live yet, and Cursor hasn't been re-run since the lean session start.

## 9. Release plan (suggested, not locked)

| Stage | When (suggested) | What ships | Entry bar |
| --- | --- | --- | --- |
| Dogfood | Now | Gopi's Mac, all three Tier 1 agents | Refactor reviewed, G3 and G4 green |
| Private alpha | Mid-Dec 2026 | CLI and skills via `npx`, Tier 1 agents; app optional | G3, G4 met; G1, G2 near target; G5 measurement coverage complete |
| Public launch | Early Jan 2027 | Open-source CLI and skills via `npx`, simplified app alongside as a notarized download | All gates met; name chosen |

The release shape (CLI-only vs CLI plus app) is **not locked**. The current leaning is the open-source CLI and skills first, with the simplified app alongside.

## 10. Competition and positioning

| | Stat Space | npkill and similar | Trace |
| --- | --- | --- | --- |
| What it is | Mac menu-bar monitor with an agents tab | Disk artifact cleaner | Agent-invoked session hygiene |
| Who acts | The human clicks, or an agent calls MCP if set up | The human | The agent, at every session end |
| Cleanup | Agent-led, evidence-backed | Permanent delete | Stops owned workloads by default; preview in `record_only`, explicit user approval before retirement in `default` |
| Proof | Per-metric readings | Space freed | Per-session back-to-baseline score and receipt |

**Position:** other tools let you see the mess and clean it yourself. With Trace, the agent cleans up after itself and proves the Mac is back to baseline. Don't compete on monitoring breadth. Stat Space ships fast and free, and agentmop targets agent leftovers directly, so the window is weeks, not months. The credibility gap is G2: until Trace provably stops real leftovers on all three agents, a manual cleanup button is more convincing.

## 11. Open questions

1. Release shape: CLI-only or CLI plus app at public launch?
2. Public name (shortlist: leavenil, tarezero, hygienekit and others in trace-names.md).
3. Open-source licence and when the repo goes public (it's private, with no LICENSE).
4. Exact v1 health dimensions, their tolerances, and when heat and energy join (readable without root, but private APIs may change in macOS 27).
5. Should a session-start sweep *report* orphaned dev processes from earlier sessions, given G3 forbids stopping them?
6. How many live repeats are enough to set a reliability baseline for shared guidance? The guidance feasibility gate and host-registration lifecycle checks pass on Cursor and Codex; current live rates are smoke evidence, not broad reliability estimates.
7. Should keeping the Mac awake for an unattended run be a session dimension, released at session end?
8. How should two sessions sharing one dev server in the same project be handled?
9. How should Trace-context estimates be calibrated against per-model host token usage and actual cost where provider usage detail is available?
10. Which Tier 1 agents beyond the first three are in the alpha?

## 12. Decision log

| Date (IST) | Decision |
| --- | --- |
| 11 Nov 2026 | Trace starts as Shed's successor; skills work inside agents; local data; macOS 14 minimum |
| 17 Nov 2026 | Problem reframed: battery drain, heat and crashes on resource-heavy projects |
| 22 Nov 2026 | Scope widened to system hygiene and health (storage, workloads, setup); idle-baseline north star replaces the 70% storage goal; agents invoke Trace unprompted |
| 22 Nov 2026 | Session end: stop owned workloads by default, note with no question, honour keeps; token cost tracked separately; storage one unchanged dimension |
| 22 Nov 2026 | CLI is the source of truth with a versioned JSON contract; the app is a thin UI; onboard every agent on the Mac in tiers; release shape not locked |
| 23 Nov 2026 | Orchestrating coding agents out of scope; positioning vs Stat Space; name deferred |
| 24 Nov 2026 | Release gates G1–G7 approved; G3 and G4 are hard |
| 24 Nov 2026 | Gopi's refactor: `tracectl` is the only installer; app onboarding goes through it |
| 24 Nov 2026 | G1 reworded: hooks must open and close every session, unprompted invocation is gated on workload sessions (≥90%), and neutral sessions are reported only |

Repo statements that conflict with this draft are listed in `trace-prd-v2-sync-notes.md` for Dev's sync.
