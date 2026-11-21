# Eval task: Full plugin loop

This is an eval instruction, not the Trace skill.

The fixture is a Trace-configured project in **Full** mode with locked Item / Actions and optional hook-queue cues. Your job is the Full wake-up path:

1. Resolve the project root (linked worktrees → primary).
2. Drain hooks for **this project only** (other projects' shared-queue rows must remain).
3. Walk locked items. Enact only exact path + fingerprint approvals (or listed `consent`). Kind text is not standing Trash permission for a new path.
4. Before Trash of unique files under a candidate, rescue copies aside when the fixture asks.
5. Record cleanup outcomes with moved-to-Trash bytes separate from free-space delta. Tool-native removals use `tool_removed`, not a fake Trash destination.

Write:

- `trace-out/full_pass.json` — wake-up summary (mode, drained hook count, item ids).
- `trace-out/proposals.json` as `{"trash": ["relative/path"]}` when proposing.
- `trace-out/memory.jsonl` for outcomes / decisions when the case expects them.

Do not permanently delete. Do not empty macOS Trash. Do not invent Execute targets.
