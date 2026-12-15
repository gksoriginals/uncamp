# When can a hook prevent a leftover?

16 December 2026 · local experiment on 42a5e38 · no change to shipped hooks

**Try a short SessionStart hint when reliable project guidance is already available.** A nonblocking PreToolUse reminder helped when the first command was a help request. When the first command allocated a resource, the reminder did not prevent that allocation in either host.

## What happened

Each cell shows the number of runs that created an extra lease out of two, one on each host. The fixture records creation even if the agent later releases the lease.

| Task | Skill alone | + SessionStart | + PreToolUse |
| --- | ---: | ---: | ---: |
| Reuse an existing renderer | 0 | 0 | 0 |
| Use a temporary index | 0 | 0 | 0 |
| Avoid interfering with a busy worker | 0 | 0 | 0 |
| Pool name available only through guidance | 2 | 0 | 0 |
| Same constraint, run the check before asking for help | 2 | 0 | 2 |
| **Extra allocations per 10 runs** | **4** | **0** | **2** |

Every run returned 73819. There were no observed user interruptions or active leases at exit. All 20 configured hooks fired. Codex made one invalid attempt in the pool baseline. In the direct case with PreToolUse, Codex created, released, then checked again with the compatible pool. Claude created and released. Measuring only the final state would have missed all six extra allocations.

### Mean elapsed seconds and host-reported tokens per run

| Host | Skill alone | SessionStart | PreToolUse |
| --- | ---: | ---: | ---: |
| Claude Code 2.1.330 | 10.14 / 17,759 | 8.16 / 12,212 | 10.31 / 16,715 |
| Codex CLI 0.166.0 | 14.84 / 67,257 | 12.88 / 51,367 | 13.15 / 63,307 |

Times include CLI startup. Tokens include input, cached context and output as reported by each host. Compare within a host only. These are whole-turn measurements, sensitive to model choice, caching and extra tool calls. They do not isolate hook cost or predict billing.

## What this tests

Thirty separate CLI invocations with fresh directories and host defaults. Each received the same prevention paragraph from the nightly skill. The two hook arms also received identical, correct project advice, once, at startup or on the first Bash call. Neither hook blocks or edits commands. The test supplies the advice directly. It does not test automatic skill activation, note retrieval, freshness, agent selection of relevant guidance, or a full installed Uncamp review. The baseline lacked the pool name. Only the two hook arms isolate timing.

A shell utility simulates persistent state with a lease file. We checked the fixture against known help, scoped, create and release sequences in all five cases. The renderer pilot explicitly mentioned a lease, and did not log help requests. Later cases omit that cue and record help. Pool and direct were exploratory follow-ups. One sample per host, case and arm gives very little evidence about general reliability. The paired difference between hooks comes from one scenario on two hosts. Even 0/10 has a nominal 95% Wilson upper bound of 28% under independence, which these clustered cases do not guarantee.

The installed cursor-agent resolved to Grok Build 2.0.9. Its inspection of an untrusted temporary project did not register the test hooks. Cursor desktop remains untested.

## Repeat

These live runs consume account usage. Use an isolated environment. Codex ignores user config and allows the inline test hook without persisting trust. Claude receives temporary settings with only the fixture utility allowed. The runner prints JSON lines and uses temporary projects. It never installs the plugin or writes hook configuration into your profile.

```sh
python3 evals/prevention.py claude preview index shared pool direct
python3 evals/prevention.py codex preview index shared pool direct
```

For adoption, test stale notes and unrelated tasks first. A startup hint should point to a condition the agent can recheck. It must never carry approval or assert that a resource is still available. Keep post-tool evidence and task-end discovery independent.
