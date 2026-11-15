# Dogfood plan — harness-native E2E

**Current: ADR-0032 supersedes the category/behavior/why grid, mandatory completion checker and Prepare Home generator below.** Show Item / Actions with wrapped 2–3-line actions. Inline action edits and detailed-memory saves use a scoped agent update with a loading icon; clear user corrections establish applicable instructions. No chat UI. History/evidence presentation is deferred. No global Ask. See [ADR-0032](adr/0032-plain-language-item-instructions.md).

**15 November 2026 update — [ADR-0030](adr/0030-automatic-memory-refresh-without-ask.md):** Ask Trace is removed, including all chat entry points and escalation. Any Ask descriptions below are superseded. Home and decision details explain local data directly. Automatic full-memory refresh runs on launch/foreground and while active across screens, with a small dock spinner and no popup or progress bar. Run retains the two-way session contract.


Skills run **in-session** or via **app-composed prompts** to Cursor/Codex ([ADR-0007](adr/0007-markdown-memory-and-skill-invocation.md)). Full cut through M2 ([ADR-0006](adr/0006-full-m0-m2-cut.md)).

## Skills (M0)

| Phase | Loop | Gate |
| --- | --- | --- |
| Record / Doubt / Cleanup / Prevent | Three skills + Decide-later queue + prepare-home | `evals/run.py --agent skill` |
| Install | Host skills folders + removable project rule + enqueue hooks | `./skills/install.sh --project …` ([ADR-0014](adr/0014-v1-install-unit.md)) |

Markdown: `~/.trace/index.md`, `<project>/.trace/memory/*.md`, `decide-later.md`, `insights.md`.

## App (M1–M2)

| Phase | Loop |
| --- | --- |
| Setup | 4-step stepper; install skills; no budgets |
| Home | Project/agent/reclaimed header, stable Resource type / Action / Why rows, bottom totals dock; no filenames or session log feed |
| Ask | Memory-first chat with integrated Send and no global scope dropdown; explicit project choice and consent before agent requests |
| Run | Per-project or all permitted; Reviewing → Actions → Execute (Trash + journal) |
| Background | Optional; only while Trace app running; never Execute; no menu bar |

## Try

```bash
./skills/install.sh --project ~/code/my-project
./scripts/package-dmg.sh && open build/dmg/Trace-dogfood.dmg
# Or from source: cd app && brew install xcodegen && xcodegen generate && open Trace.xcodeproj
python3 evals/run.py --agent skill
```

Full Setup → Home → Ask → Run lives in the main window. There is no menu bar companion ([ADR-0012](adr/0012-no-menu-bar-companion.md)).
