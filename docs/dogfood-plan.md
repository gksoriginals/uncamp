# Dogfood plan — harness-native E2E

**Status: dated dogfood record (21 November 2026), not a live implementation checklist.** Product shaping continues under [ADR-0050](adr/0050-product-shape-after-dogfood.md). For current behavior, use [the implementation guide](engineering.md) and source code. ADR-0032 supersedes category/behavior/why, Prepare Home, and the mandatory completion checker. ADR-0030 removed Ask Trace.

Skills run **in-session** or via **app-composed prompts** to Cursor/Codex ([ADR-0007](adr/0007-markdown-memory-and-skill-invocation.md)). Full cut through M2 ([ADR-0006](adr/0006-full-m0-m2-cut.md)).

## Skills (M0) — done

| Loop | Gate |
| --- | --- |
| Hygienic setup / session-end / memory writer + Item / Actions | `evals/run.py --agent skill` |
| Install unit (skills, rule, enqueue hooks, Cursor local plugin) | `./scripts/install-skills.sh --project …` ([ADR-0014](adr/0014-v1-install-unit.md), [ADR-0050](adr/0050-product-shape-after-dogfood.md)) |
| Agent project review | Trace MCP `trace_review_project` + session-end skill; the old `full_pass.py` CLI handoff is retired by [ADR-0094](adr/0094-situation-based-shared-project-guidance.md) |

Markdown: `~/.trace/index.md`, `<project>/.trace/memory/*.md`, optional deferred `decide-later.md`.

## App (M1–M2)

| Phase | Loop | Dogfood note |
| --- | --- | --- |
| Setup | 4-step stepper; install skills; no budgets | Exercised |
| Home | Item / Actions, reclaimed totals, automatic local refresh | Exercised; offline reads only |
| Run | Reviewing → informational proposal cards | Agent writes coverage and proposal memory; app does not execute or Trash. |
| Background | Optional hourly project review while Trace app process runs | Never executes cleanup; stops when app quits. |

## Try

```bash
./scripts/install-skills.sh --project ~/code/my-project
./scripts/package-dmg.sh && open build/dmg/Trace-dogfood.dmg
# Or from source: cd app && brew install xcodegen && xcodegen generate && open Trace.xcodeproj
python3 evals/run.py --agent skill
python3 -m unittest discover -s cli/trace_runtime/tests -v
```

Full Setup → Home → Run lives in the main window. There is no menu bar companion ([ADR-0012](adr/0012-no-menu-bar-companion.md)). See [app/README.md](../app/README.md) for the current surface contract.
