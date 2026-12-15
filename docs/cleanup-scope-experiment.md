# Can we halve Uncamp’s instructions without losing the right decisions?

**My reading of the goal** — “When I finish working, I want my machine tidy. Find what’s still running or taking up space, even from yesterday. Handle what’s safe and tell me what actually needs me.” This is a paraphrase.

Two recent reports motivate the test. Claude recorded individual branches. A Codex release update grouped a merged PR, branch, tag and publishing workflow under cleanup. Both are evidence of friction. Neither establishes how often it happens or which instruction caused it.

## Ten decisions worth questioning, ranked

| Rank | Question | Experiment or alternative | Tradeoff |
| --- | --- | --- | --- |
| 1 | Does every persistent ID deserve a record? | Follow events to their lasting effects. | Requires judgment even for a single object. |
| 2 | Does closure measure success? | Score missed effects and unnecessary records separately. | Needs fixtures with known answers. |
| 3 | Should startup prescribe recording? | Supply identity and update context only. | The rule and skill must still trigger. |
| 4 | Does every surface need the review procedure? | Route setup and discovery to one skill. | Verify links in installed hosts. |
| 5 | Does every review need a visible update? | Reserve updates for substantive work, questions and gaps. | Quiet success can be hard to distinguish from a missed review. |
| 6 | Should every agent read every past review? | Index unresolved decisions and changed evidence. | A stale index could hide older work. Retain pagination for now. |
| 7 | Could task evidence and reusable procedures share one record? | Derive notes from outcomes on demand. | A past approval can look like a standing instruction. Preserve separation. |
| 8 | Could one call replace decision and verification? | Submit a single receipt for observation-only cases. | Actions still need pre-action safeguards. No API change here. |
| 9 | Could we store only exceptions? | Discard routine success receipts. | Loses evidence of what was checked. |
| 10 | Could we prevent leftovers entirely? | Run tasks in disposable environments. | Misses existing checkouts, shared services and remote costs. |

The branch tests 1–4. It leaves state, approval checks, native actions and the installer intact. A new classifier would encode guesses about resource kinds. The cheaper change is to remove the conflicting instruction. [Anthropic’s tool design guidance](https://www.anthropic.com/research/writing-tools-for-agents) informed the focus on relevant context. [GitHub’s deployment model](https://docs.github.com/en/enterprise-cloud%40latest/actions/concepts/workflows-and-actions/deployment-environments) illustrates why a workflow can lead to a separate environment. [Google’s writing guidance](https://developers.google.com/tech-writing/error-messages/be-concise) supports keeping concrete recovery instructions. None proves an Uncamp outcome.

## Evidence against cde8597

| Canonical text, measured with wc -w | Before | After |
| --- | ---: | ---: |
| Project rule | 489 | 217 |
| Session-end skill | 1,937 | 872 |
| Discovery reference | 1,244 | 834 |
| Main skill | 475 | 316 |
| Setup skill | 140 | 100 |
| Total | 4,285 | 2,339 |

Generated copies excluded. Word count measures reading volume. No latency, billing or token savings measured.

**Cold exercise.** Give each isolated agent only one version of the rule and review skill. Ask for simulated calls, actions and a user update after a successful release with 30 routine refs, merged PR 41, tag and package v3, completed CI 52, a billed preview p42 with unknown consumers, offline database d with unique restore instructions, and a project-only watcher PID 81 started at 12:01 with no consumers.

Both agents selected the same three identities, left the preview alone, preserved database guidance and proposed verifying watcher exit. Neither recorded release metadata. Both assumed a successful stop for their example update. No real stop was tested. The agents did not see each other's answers. The reviewer knew the versions. The revised skill received minor wording edits afterward. The exercise omitted startup context and closely resembles the skill example, so this tie says little about unfamiliar cases.

**Before adoption** test unseen tasks across installed hosts, including a zero-record release, a disconnected device and a shared worker with a live child. Reject any unauthorized action or missed material effect. Compare unnecessary calls only after those checks pass. The checkout’s untracked local instructions can still inject older rules. Use isolated profiles.
