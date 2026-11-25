# Trace PRD v2 (draft)

**Status:** Draft for Gopi's review · **Owner:** Gopi · **Date:** 24 Nov 2026 (IST) · **Replaces:** docs/prd.md v0.2 (product intent only; engineering lives in ADRs and docs/engineering.md) · **Name:** "Trace" is a working name; the public name is TBD.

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

**Health metric:** a composite of the session's n scored readings, each comparing its own start value with its end value using that metric's tolerance. V1 has four scored readings: `processes`, `memory_bytes`, `cpu_percent`, and `disk_bytes`. Processes means eligible session-owned processes still present after cleanup; memory and CPU readings cover only the processes Trace can reliably attribute; disk measures tracked growth. Listening ports and host-wide container/simulator counts are not scored. These measurements are not an exhaustive inventory of project resources. At task completion (not on interim/status replies), the harness reviews resources created or changed by the task and project-known resources identified as affecting the baseline, using project instructions, current Item / Actions, task context, and relevant primary documentation. Presence at task start means the resource is not presumed session-owned; it does not exempt a researched obsolete resource from retirement. The review stays within task effects and relevant project-known resources; Trace does not scan the whole Mac. The harness establishes exact identity, purpose, supersession, consumers, source of truth, recreation risk, and native lifecycle before retiring a resource. When evidence clearly establishes that a resource is obsolete or superseded and safe to retire, the researched lifecycle is sufficient authority to act; otherwise the resource stays untouched and is reported unresolved. User instruction can also decide a scoped action. The harness rechecks identity, uses the documented native lifecycle, verifies the result, and records the decision and outcome in Item / Actions. The session record’s `Back to baseline` label means only that all reliable scored readings are within tolerance; it is not an exhaustive resource claim. The harness reports identified baseline-affecting resources as restored, retired, explicitly kept, or unresolved. It may say the project returned to its idle baseline only when those effects are accounted for; unresolved or unmeasured identified effects stay visible and prevent that broader claim. Partial or missing readings are never passes. Setup cues are a separate supporting metric and do not change the baseline score.

Baseline restoration includes a bounded review of identified pre-existing candidates when project evidence says they affect the baseline; it is not an opt-in tidy-up and is not a whole-Mac scan. The harness first looks for evidence of supersession, then checks current references and consumers across configured projects, relevant lifecycle conditions recorded in Item / Actions, source-of-truth risk, and whether the resource can be recreated safely. Age is only a weak project-relative signal, never a rule by itself. When the exact identity, obsolescence, lack of active consumers, and native retirement method are established, the harness acts and verifies without asking the user to repeat the researched decision. If evidence is incomplete or conflicting, it leaves the item untouched and reports what remains unknown. Filesystem items go to macOS Trash, never permanent deletion; native tool cleanup uses the documented operation. Protected paths, suppressions, mode restrictions, and action-time identity/fingerprint rechecks still apply. Each review records inspected and unreviewed scope, decision basis, sources and consumers checked, exact identity, native action and verification, and any later correction or regret. Reliable numeric impact uses `resource_observation` with its native source, method, units and scope; unknown or incomparable values remain unknown. This adds no resource categories or age thresholds.

| Dimension | v1 | Later |
| --- | --- | --- |
| Session-owned processes and process trees remaining after cleanup | ✓ | |
| Listening ports and host-wide container/simulator counts | | |
| Memory and CPU held by remaining session-owned processes | ✓ | |
| Storage delta (project, shared caches, `/tmp`) | ✓ | |
| Heat and energy (thermal state, per-process energy) | | ✓ |

A session reads **Back to baseline** or **N off**, naming what is off. Partial readings (late start, unreadable path) are labelled partial, never passed.

**Supporting metrics:**
- **Unprompted invocation rate:** sessions where the agent used Trace without being asked.
- **Leftovers stopped by Trace** vs leftovers that died on their own.
- **Trace token cost per session**, kept separate from the host agent's own tokens.
- **Safety:** wrong stops (target 0), keep requests missed or misread (target 0).
- **Storage reclaimed**, with Trash bytes and measured free-space change reported separately.
- **Obsolete-resource reviews:** candidate proposals, supersession and reference evidence checked (including other configured-project consumers), user approvals/declines, verified outcomes, and later reversals/regrets. Report review coverage and decision/outcome rates separately; they do not alter the baseline score.
- **Measured obsolete-resource impact:** before/after footprint, recoverability, or another project-defined impact only when a native source measures it reliably. Preserve the method, units, and scope; unavailable or incomparable values remain unknown, not zero or an estimate presented as fact.

**Retired:** the 70% agent-created-storage target.

## 4. Principles

1. **The agent cleans up after itself.** Trace is invoked by coding agents through rules, skills and lifecycle hooks. No daemon, sampler or always-on monitor.
2. **Restore the baseline with evidence.** Task ownership is established from provenance. It controls default process stopping; it does not exempt a project-known obsolete resource from a researched lifecycle review. No age-only decisions or whole-Mac sweeps.
3. **Retire through safe native lifecycles.** Session-owned workloads stop and are recorded by default. Evidence-backed retirement may move eligible files to Trash after current safety and fingerprint checks; Trace never permanently deletes or empties Trash. Durable Trace state stays protected.
4. **Tell, don't ask.** The session-end note is short, goes through the agent and never ends in a question.
5. **Prove it.** Every session has a measured before and after and a receipt of what was stopped, kept and freed.
6. **Measured usage.** Trace's own context exposure is measured separately from host-reported usage and compared across equivalent work; neither has a hard token cap.
7. **One modular system.** Storage, workloads, setup and health are dimensions of one session. Storage behaviour stays as it is unless there's a serious bug.
8. **The harness judges, Trace supports.** The agent identifies resources and chooses project-native documented methods; Trace supplies generic safety boundaries, measurement and memory, without a built-in resource/action catalog.
9. **Local-first.** Records stay on the Mac.

## 5. Scope and non-goals

**In scope:** workloads, storage and setup created or changed by coding-agent sessions on macOS 14+; per-project memory of keep preferences; onboarding every agent on the Mac; per-session health and token receipts.

**Non-goals:**
- Orchestrating, routing or choosing coding agents or models (Gopi, 23 Nov: does not fit Trace).
- A general system monitor, live dashboard or menu-bar meters.
- Whole-Mac cleaning (system junk, Mail, Photos, app uninstall, duplicate files).
- Whole-Mac cleaning or touching resources outside task effects and relevant project-known baseline resources.
- Permanent deletion or emptying Trash.
- Cloud sync, accounts or telemetry.

## 6. Experience

**In the agent (the main surface).** Onboarding writes a tagged rule and installs skills and hooks. At session start a cheap baseline is captured. While working, the agent uses the Trace skills (hygienic setup, session-end cleanup, memory writer) without being asked. At task completion (not on interim/status replies), the agent reviews task effects and relevant project-known baseline resources, then uses documented native lifecycles when current evidence establishes an exact safe action. It acts on a researched retirement decision and verifies it; it leaves unresolved resources untouched and names the missing evidence. The SessionEnd hook independently verifies and stops eligible session-owned processes; it does not discover or operate every resource type. `record_only` prevents disk and tool-native retirement, but it does not disable eligible SessionEnd process stops. The agent posts one line, for example:

> Four baseline readings in tolerance · stopped 3 verified resources · restored one project service · unresolved: none · freed 1.2 GB · Trace 14k tokens

"Keep this resource running" is honoured, and remembered in project Item / Actions when the user wants a reusable project instruction. Uncertain ownership or lifecycle is left unchanged and named in the note. A resource becomes reusable project knowledge only after its purpose and native procedure are researched and the action is verified. To inspect, the user asks the agent or opens the app.

**CLI (`tracectl`, the source of truth).** `npx <name> init` detects every coding agent on the Mac, shows each one's tier and what it will write, then installs. `status`, `doctor` and `uninstall` complete the set, all with versioned `--json` and working with the app closed. Uninstall leaves nothing except project records the user keeps.

**App (thin surface).** A native Mac window over the CLI's data: Insights opens first and uses project, period, agent, and outcome filters. Its first chart combines the four current baseline metrics across sessions; one before-and-after chart per metric follows immediately. Legacy metric IDs outside the current baseline contract are not shown as current baseline outcomes. Setup and other Trace impact charts follow separately. Partial, missing, and unscored readings remain distinct, and only completed, reliable readings count as baseline successes. The sidebar has one destination per tracked project; each project retains its existing cards and actions. The app has no backend logic of its own, never executes Trash and never monitors.

## 7. Supported agents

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
| Cleanup | Always asks | Permanent delete | Stops owned workloads by default; Trash with consent for disk |
| Proof | Per-metric readings | Space freed | Per-session back-to-baseline score and receipt |

**Position:** other tools let you see the mess and clean it yourself. With Trace, the agent cleans up after itself and proves the Mac is back to baseline. Don't compete on monitoring breadth. Stat Space ships fast and free, and agentmop targets agent leftovers directly, so the window is weeks, not months. The credibility gap is G2: until Trace provably stops real leftovers on all three agents, a manual cleanup button is more convincing.

## 11. Open questions

1. Release shape: CLI-only or CLI plus app at public launch?
2. Public name (shortlist: leavenil, tarezero, hygienekit and others in trace-names.md).
3. Open-source licence and when the repo goes public (it's private, with no LICENSE).
4. Exact v1 health dimensions, their tolerances, and when heat and energy join (readable without root, but private APIs may change in macOS 27).
5. Should a session-start sweep *report* orphaned dev processes from earlier sessions, given G3 forbids stopping them?
6. Does Trace expose MCP and `--json` reads for bots and MCP-first hosts? ADR-0014 currently says no MCP.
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
| 24 Nov 2026 | Gopi's refactor (ADR-0081): `tracectl` is the only installer; app onboarding goes through it |
| 24 Nov 2026 | G1 reworded: hooks must open and close every session, unprompted invocation is gated on workload sessions (≥90%), and neutral sessions are reported only |

Repo statements that conflict with this draft are listed in `trace-prd-v2-sync-notes.md` for Dev's sync.
