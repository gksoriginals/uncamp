---
name: trace-session-end
description: At project-work end, stop session-owned workloads by default unless kept, record baseline and usage, and use Trash only with approval.
---

# Trace session end

Run the project-local `tracectl brief` and use its exact session ID. Do not read or explore Trace internals (`.trace/skills`, `.trace/hooks`, `.trace/bin`, `~/.*/skills/trace_runtime`, `.trace/sessions`, `.trace/state`); use only `tracectl brief`, `tracectl formats` and `tracectl session-status`.

- Run `tracectl full-pass` when there is setup, reconciliation or inventory work. Walk locked Item / Actions, honor suppressions, record relevant findings, and consume any reconciliation hint after walking the items.
- SessionEnd stops noted and verified processes this session started. If the host has no lifecycle hook, run `tracectl session-end` when the session actually ends.
- If the user asks to keep one running, note that exact workload with `tracectl note-workload --session-id ID --file -` and `"keep": true` (optional `"reason"`; the pid alone is enough if `ps` is blocked). Use `tracectl prefs keep-workload` only when the user wants that kind always kept. Background or `nohup` wording is not a keep request.
- Note detached workloads when launched. Confirm process identity before signaling and leave ambiguous ownership to the harness.
- Trash needs current consent or exact path-and-fingerprint approval, plus a fresh recheck (`tracectl consent-check --from-memory`, `tracectl rescue-paths`). Protect never-touch paths. `record_only` forbids disk and tool-native removal. The user empties Trash.
- If ownership or disk consent is unclear, ask in the harness and preserve the unresolved decision. Record actual outcomes.

Use `tracectl formats <topic>` for input shapes. Leave unconfigured or opted-out projects alone. End with a short completion note that is a statement, never a question.
