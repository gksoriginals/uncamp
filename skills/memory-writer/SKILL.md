---
name: trace-memory-writer
description: Use without being asked during the turn or at the end of the turn after the session created a build directory, created a cache, or created a virtualenv. Record it in project memory. Do not delete files.
---

# Trace — memory writer

Preserve provenance for project-work storage. Do **not** delete or move files. Do **not** invent creators. Separate observed / inferred / verified.

## When to use

- After creating builds, caches, environments, containers, models, or datasets
- After a setup change you want to recreate later
- After a cleanup outcome, scoped review or coverage receipt
- When correcting an earlier memory event (append a new event; leave the old one)

## Steps

1. Identify each artifact or event from this session (path or tool-native id).
2. Draft version-1 JSON events with firm fields: `schema_version` 1, `event_id`, `event_type`, `what` (id, kind, location), `why`, `claim`, `agent` (harness, session_id), `project` (id, consumers), `created` (at with timezone, source), `can_go_when`, `evidence_ids`, `correction_of` (null if not a correction). Use one stable `agent.session_id` for the whole coding turn/Run so Home can group related outcomes into a single Actions card.
3. Preserve structured cleanup outcomes per the shared cleanup outcome contract (`../trace-shared/cleanup-records.md` in an installed host; `../shared/cleanup-records.md` in the source repository). Record completed scoped reviews even when nothing needs cleanup; a missing or partial inspection must not be recorded as clean. Coverage receipts may include `review.status`, `review.inspected` and `review.unreviewed` to distinguish completed, partial and failed work. Use measured bytes and completeness rather than deriving savings from prose.
4. Write `why` as a short owner-facing paragraph (what happened and why it matters). No shell commands, schema field names, or harness jargon — Home shows this prose on Actions. Redact secrets from `why` and recipes. Never copy tokens or passwords into the log.
5. Append via the shared recorder (preferred):

```bash
python3 "$TRACE_SKILLS/memory-writer/scripts/record.py" \
  --project-root . --project-id "<project-id>" \
  --events events.json
```

Default notes: `<project>/.trace/memory/*.md`. Index: `~/.trace/index.md` (or `$TRACE_HOME/index.md`). JSONL remains available for eval and compatibility fixtures.

6. For shared stores, list known consumers; if any consumer is unknown, say so and use `claim: inferred`. Never call it unused.
7. `can_go_when` is a condition (task done, no consumers), never “it is old.”
8. Original datasets and source checkouts are sources of truth, not disposable because of age.

## Safety

- Never permanently delete. Never Trash from this skill.
- Protected paths stay untouched.
- Memory is advisory; it does not authorize cleanup.
