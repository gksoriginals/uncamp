# Dogfood plan — harness-native E2E

**Status: local dogfood complete (21 November 2026).** Product shaping continues under [ADR-0050](adr/0050-product-shape-after-dogfood.md). ADR-0032 supersedes category/behavior/why, Prepare Home, and the mandatory completion checker. ADR-0030 removed Ask Trace.

Skills run **in-session** or via **app-composed prompts** to Cursor/Codex ([ADR-0007](adr/0007-markdown-memory-and-skill-invocation.md)). Full cut through M2 ([ADR-0006](adr/0006-full-m0-m2-cut.md)).

## Skills (M0) — done

| Loop | Gate |
| --- | --- |
| Hygienic setup / session-end / memory writer + Item / Actions | `evals/run.py --agent skill` |
| Install unit (skills, rule, enqueue hooks, Cursor local plugin) | `./skills/install.sh --project …` ([ADR-0014](adr/0014-v1-install-unit.md), [ADR-0050](adr/0050-product-shape-after-dogfood.md)) |
| Full drain → walk → enact | `shared/scripts/full_pass.py` + session-end skill ([ADR-0049](adr/0049-full-plugin-enact-loop.md)) |

Markdown: `~/.trace/index.md`, `<project>/.trace/memory/*.md`, optional deferred `decide-later.md`.

## App (M1–M2)

| Phase | Loop | Dogfood note |
| --- | --- | --- |
| Setup | 4-step stepper; install skills; no budgets | Exercised |
| Home | Item / Actions, reclaimed totals, automatic local refresh | Exercised; offline reads only |
| Run | Reviewing → Actions → Execute (Trash + journal) | Execute path shipped in app; deep catch-up polish is M2 |
| Background | Optional; only while Trace app running; never Execute; no menu bar | As designed |

## Try

```bash
./skills/install.sh --project ~/code/my-project
./scripts/package-dmg.sh && open build/dmg/Trace-dogfood.dmg
# Or from source: cd app && brew install xcodegen && xcodegen generate && open Trace.xcodeproj
python3 evals/run.py --agent skill
python3 -m unittest discover -s skills/shared/tests -v
```

Full Setup → Home → Run lives in the main window. There is no menu bar companion ([ADR-0012](adr/0012-no-menu-bar-companion.md)).
