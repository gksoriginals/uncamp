# Dogfood plan — harness-native E2E

**Status: dated dogfood record (21 November 2026), not a live implementation checklist.** For current behavior, use [the implementation guide](engineering.md) and source code. Later work superseded category/behavior/why, Prepare Home, and the mandatory completion checker. Later work removed Ask Trace.

Skills run **in-session** or via **app-composed prompts** to Cursor/Codex. Full cut through M2.

## Skills (M0) — done

| Loop | Gate |
| --- | --- |
| Hygienic setup / session-end / memory writer + Item / Actions | `evals/run.py --agent skill` |
| Install unit (skills, rule, enqueue hooks, Cursor local plugin) | `./scripts/install-skills.sh --project …` |
| Agent project review | Trace MCP `trace_review_project` + session-end skill; the old `full_pass.py` CLI handoff is retired |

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

Full Setup → Home → Run lives in the main window. There is no menu bar companion. See [app/README.md](../app/README.md) for the current surface contract.
