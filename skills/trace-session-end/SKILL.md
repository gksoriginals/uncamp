---
name: trace-session-end
description: At project-work end, stop session-owned workloads by default unless kept, record baseline and usage, and use Trash only with approval.
---

# Trace session end

- When you start something that keeps running (server, watcher, job), record it once from what you already know: `tracectl note-workload --session-id ID --file -` with `{"pid": PID, "kind": "dev-server"}`. The session ID is in the SessionStart line.
- When the user asks to keep something running, start it with `tracectl keep --session-id ID [--kind KIND] [--reason TEXT] -- <command>`: Trace starts it detached from your shell (output in `.trace/tmp`), records it as kept and prints the pid. For something already running, note its pid with `"keep": true`. Background or `nohup` wording is not a keep request. Use `tracectl prefs keep-workload --kind KIND` only when the user wants that kind always kept.
- No inventory, help, doctor or status calls are needed: SessionEnd snapshots and diffs the process table and stops what this session started and did not keep. If the host has no lifecycle hook, run `tracectl session-end` when the session actually ends.
- Do not read Trace internals (`.trace/`, `~/.*/skills/trace_runtime`). Confirm process identity before signaling anything yourself.
- Trash needs current consent or exact path-and-fingerprint approval, plus a fresh recheck (`tracectl consent-check --from-memory`, `tracectl rescue-paths`). Protect never-touch paths. `record_only` forbids disk and tool-native removal. The user empties Trash.
- If ownership or disk consent is unclear, ask in the harness. Leave unconfigured or opted-out projects alone.

End with a short completion note that is a statement, never a question.
