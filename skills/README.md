# Trace skills

Portable Agent Skills for Cursor and Codex. The Mac app reads what they write.

## Invocation (ADR-0007)

1. **In-session** — installed in the host skills folder; used while you code.
2. **Composed prompt** — Trace.app sends skill `SKILL.md` + params + inputs to a Cursor ACP / Codex instance (Run Reviewing and item memory updates).

## Product install

| Skill | Folder |
| --- | --- |
| Hygienic setup | `hygienic-setup/` |
| Session-end cleanup | `session-end-cleanup/` |
| Memory writer | `memory-writer/` |
| Item / Actions table and conversation | `trace/` |

Shared core: `shared/` (schemas, markdown frontmatter, safety, Trash, compose).

```bash
./skills/install.sh
./skills/install.sh --project ~/code/my-project
./skills/install.sh --uninstall --project ~/code/my-project
./skills/install.sh --opt-out --project ~/code/my-project
```

`--project` also writes the rule and the enqueue-only hooks ([ADR-0014](../docs/adr/0014-v1-install-unit.md)). Hook lines go to `~/.trace/hook-queue.jsonl`. The app or the next session drains that file. The hook does not Trash.

## On-disk layout

- `~/.trace/index.md`
- `<project>/.trace/memory/*.md`
- `<project>/.trace/decide-later.md`
- `<project>/.trace/item-edits/` (app-owned update coordination)

## Prove

```bash
python3 evals/run.py --agent skill
```

## Review-first lifecycle

The harness interprets project-work storage events in context. Ordinary work reviews the resource that surfaced and records coverage gaps without waiting for a full scan. App Run requests a comprehensive review for selected projects. Project memory contains local facts; abstract local skills may generalize a procedure across projects. A `coverage_receipt` may carry `review` with status, inspected and unreviewed scopes. A `cleanup_proposal` must be verified and carry an explicit `proposal` action and reason. Only explicit user instructions within their applicable scope authorize cleanup; a proposal or past outcome alone does not. See [ADR-0022](../docs/adr/0022-review-first-agent-lifecycle.md).

Current instructions and revision rules: [shared/item-memory.md](shared/item-memory.md). The trace skill exposes the local table and supports conversation about item actions. The completion checker and Prepare Home generator are retired (ADR-0032).
