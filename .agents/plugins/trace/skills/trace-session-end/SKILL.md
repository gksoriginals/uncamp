---
name: trace-session-end
description: Review session-owned resources, restore project state, record outcomes, and use Trash only with approval.
---

# Trace session end

At task completion, invoke this skill before reporting done. Review task-created/changed persistent resources against project docs and Item / Actions; never for interim/status replies. Process diff is incomplete.

Leave task-baseline items alone unless the user directs that exact change. For task-owned resources, establish purpose, scope, ownership, consumers, recreation/source-of-truth risk, exact identity and native lifecycle. Recheck identity; honor mode/keeps; act natively, verify, report uncertainty.

Review obsolete items only when asked or related work touched them. Never stop baseline items by default or remove without explicit approval. Check supersession, references, consumers, `can_go_when`, and recreation/source-of-truth risk; age is only a project-relative cue. Present candidates with evidence, uncertainty and recovery. Record proposal, decision, outcome, regret and measured impact; unknown stays unknown.

SessionEnd handles eligible processes only. Note long-lived ones with `tracectl note-workload --session-id ID --file -` and `{"pid": PID}`; add `"keep": true` only on explicit request.

Check `tracectl items --json`. Record each verified native action as a new `cleanup_outcome`, even when reusing an instruction. Use the current task ID from `session-status`; an old receipt never covers this action. If no exact instruction exists, use memory-writer to add the researched procedure and outcome. Use project-local `brief`/`formats`; avoid `--help` and never read Trace internals.

Disk removal needs current consent or exact path-and-fingerprint approval, a fresh identity check, and macOS Trash. Protect never-touch paths; `record_only` forbids removal. Ask if ownership or consent is unclear. Leave unconfigured/opted-out projects alone.
