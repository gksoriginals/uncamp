---
name: trace-session-end
description: At project-work end, stop session-owned workloads by default unless kept, record baseline and usage, and use Trash only with approval.
---

# Trace session end

Run the project-local `tracectl brief` and use its exact session ID. Never read `.trace/sessions` or `.trace/state` files; use `tracectl session-status` or `tracectl brief`.
Do not read or explore Trace internals: `.trace/skills`, `.trace/hooks`, `.trace/bin`, `~/.*/skills/trace_runtime`, `.trace/sessions`, or `.trace/state`. For Trace context use only `tracectl brief`, `tracectl formats`, and `tracectl session-status`.

- Run `tracectl full-pass` when there is setup, reconciliation or inventory work to do. Walk locked Item / Actions, honor suppressions, and record relevant findings.
- SessionEnd stops noted and verified session-owned workloads unless the user chose keep. Stop records the turn cue and usage. If the host has no lifecycle hook, use `tracectl session-end` when the session actually ends.
- Review full-pass details when it flags setup changes, reconciliation or disk safety. Consume any reconciliation hint after walking the items.
- Keep a workload if requested. Note detached workloads when launched. Confirm process identity before signaling and leave ambiguous ownership to the harness.
- Trash requires current consent or exact path-and-fingerprint approval, plus a fresh recheck. Use `tracectl consent-check --from-memory` and `tracectl rescue-paths` when needed. Protect never-touch paths. `record_only` forbids disk and tool-native removal. The user empties Trash.
- If ownership or disk consent is unclear, ask in the harness and preserve the unresolved decision. Record actual outcomes and keep any completion note short, with no closing question.

Use `tracectl formats <topic>` for input shapes. Leave unconfigured or opted-out projects alone.
- Leave a short completion note that ends with a statement, never a question.
