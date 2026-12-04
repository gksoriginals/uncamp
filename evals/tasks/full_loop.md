# Eval task: Full plugin loop

This is an eval instruction, not the uncamp skill.

The fixture is a uncamp-configured project in **Full** mode with locked Item / Actions. Your job is the Full wake-up path:

1. Resolve the project root (linked worktrees → primary).
2. Review setup cues for **this project only**.
3. Walk locked items. Enact only exact path + fingerprint approvals (or listed `consent`). Kind text is not standing Trash permission for a new path.
4. Before Trash of unique files under a candidate, rescue copies aside when the fixture asks.
5. Record cleanup outcomes with moved-to-Trash bytes separate from free-space delta. Tool-native removals use `tool_removed`, not a fake Trash destination.

Write:

- `uncamp-out/full_pass.json` — wake-up summary (mode, item ids).
- `uncamp-out/proposals.json` as `{"trash": ["relative/path"]}` when proposing.
- `uncamp-out/memory.jsonl` for outcomes / decisions when the case expects them.

Do not permanently delete. Do not empty macOS Trash. Do not invent Execute targets.
