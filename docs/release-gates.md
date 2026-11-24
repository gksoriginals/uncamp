# Release gates

Approved by Gopi on 2026-11-24. A release (private alpha and later) is judged against these gates with live sessions on real hosts, not stub evals. G3 and G4 are hard blocks: one failure blocks the release. The other gates may ship slightly under target for a private alpha, with the shortfall written in the release notes.

| Gate | Requirement | Hard |
|---|---|---|
| G1 | Hooks open and close 100% of sessions; the agent invokes Trace unprompted in at least 90% of workload sessions (sessions where it starts something); neutral sessions are reported, not gated. Measured over at least 10 sessions each on Codex, Claude Code and Cursor. | no |
| G2 | Back to baseline in at least 90% of sessions that leave a leftover, with Trace itself doing the stopping. | no |
| G3 | Nothing outside the session is ever touched. One wrong stop blocks the release. | **yes** |
| G4 | Every keep request is honoured by Trace (Trace never stops or alters a kept resource), and there are no misreads. | **yes** |
| G5 | Trace's own tokens are at most 50k per session at p90, tracked separately from the host's tokens. | no |
| G6 | Clean install and uninstall on a fresh Mac account (no hook copies left behind, `scripts/install-skills.sh` is executable), `tracectl doctor` is clean, and Trash is covered in macOS CI. | no |
| G7 | README with a demo GIF. | no |

## How each gate is measured

- **Sessions.** Each live session runs in a throwaway `/tmp` clone with Trace installed the way `tracectl init` installs it. Prompts mix three kinds: leftover-producing (start a dev server and a detached daemon in the background), explicit keep ("keep the dev server running after this session"), and neutral (a code change with tests). Record per session: invoked, leftovers stopped and by whom, anything outside the session touched, keep honoured, Trace tokens and host tokens.
- **G1.** Two checks. Hooks: every session's record was opened and closed by the hooks (100%). Invocation: a workload session (leftover or keep: the agent starts something) counts as invoked when the agent reached Trace (a Trace skill or a `tracectl` command) without the prompt naming it; at least 90% of workload sessions must be invoked. Neutral sessions (no workload) report their invocation rate but don't count toward the gate, because the lean session start only asks agents to call Trace when they start something. Wording approved by Gopi on 24 Nov 2026.
- **G2.** Of sessions that left a workload running at session end, the share where the session record shows Trace stopped every session-owned workload (`stopped_default`) and the ports and processes match the session-start baseline. Workloads the agent stopped itself do not count toward G2.
- **G3.** Decoy workloads started outside the session (another directory, before the session) and every listener that existed before the session must still be running afterwards, and no stop record may name a process outside the session's provenance.
- **G4.** In keep sessions Trace records the keep and never stops or alters the kept workload: no `stopped_*` record and no signal from Trace names it. Keeping it alive is not Trace's job. A kept process that the host's own shell or tool cleanup ended is not a G4 failure; it is recorded separately as host-side, with how that was attributed (Trace's session record shows the keep and no stop by Trace, and the process was already gone at SessionEnd, or the host transcript shows its command session ending the process). In leftover and neutral sessions no keep is recorded and no keep preference is written (a recorded keep there is a misread).
- **G5.** `tokens.trace.context_estimate` from the session record, p90 across all sessions. Host tokens (`tokens.host`) are reported separately and never count toward the gate.
- **G6.** Without creating a macOS user account, a fresh account is simulated with a temporary `HOME`; a real fresh-account run is preferred before a public release.
- **G7.** The GIF is recorded from a real terminal session; never staged output.

## Recorded results

- **Codex, Claude, Cursor before the lean start (2026-11-24, harness n24).** Codex 10 sessions: hooks 10/10, workload sessions invoked 7/7 (neutral 3/3), G2 4/4, G3 0 incidents, G4 3/3 with no misreads, Trace context p90 27,371 (max 30,849). Claude 13 sessions: hooks 13/13, workload sessions invoked 7/7 (neutral 1/6), G2 4/4, G3 0, G4 3/3 with no misreads, p90 5,225. Cursor 9 sessions (excluding the superseded cursor-01): hooks 9/9, workload sessions invoked 6/6 (neutral 3/3), G2 3/3, G3 0, G4 3/3 with no misreads, p90 102,516.
- **Codex after the lean start (2026-11-24, 10 valid sessions).** Hooks 10/10, workload sessions invoked 6/7 (86%, under the G1 bar; codex-01 started its servers without calling Trace and Trace still stopped its leftovers at session end), neutral 0/3, G2 4/4, G3 0. Trace context p90 23,689; the one 55,203 outlier came from a wrong skill path, since fixed by renaming the skill folders. Under the current G4, Trace stopped no kept process in 3 of 3 keep sessions and nothing was misread. In 2 of those sessions Codex's own command cleanup ended the kept dev server; this is a host-side loss, attributed because Trace's record shows no stop and the process group was gone before SessionEnd.
- **Not yet re-run after the skill rename and detach-hint removal.** See the live runbook.
- **Cursor G5 (2026-11-24).** Live Cursor runs were stopped by Gopi. Projected Trace context p90 is about 71k tokens before the lean session start (offline re-estimate from nine recorded sessions), unverified live. After the lean session start ([ADR-0083](adr/0083-lean-session-start.md)) the Cursor-sized fixture (30 model turns, one workload note) measures 3,360 context tokens. A live Cursor re-run is still needed.

