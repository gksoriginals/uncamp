# ADR-0060: Thin `tracectl` CLI on PATH for wake helpers

- **Status:** accepted
- **Date:** 2026-11-21
- **Deciders:** Gopi
- **Related:** [ADR-0014](0014-v1-install-unit.md), [ADR-0054](0054-what-why-harness-chooses-how.md), [ADR-0059](0059-collapse-discovery-full-record-only.md)

> **Partial supersession:** The helper-generated `inventory_work` behavior is superseded by [ADR-0064](0064-harness-owned-discovery-and-resource-scope.md). `tracectl` remains the thin path for draining and listing Trace state; optional `find-signals` remains an explicit shortcut.

## Context

Live SessionStart wakes that embedded `sys.executable` (e.g. Homebrew `…/python3.15`) were refused by headless allowlists that only permit `python3`. A bare `full_pass.py` was hard to resolve. Installing a CLI named `trace` clashes with macOS `/usr/bin/trace`, and copying the CLI alone to `~/.local/bin` made helpers resolve as `~/.local/bin/full_pass.py` (missing).

## Decision

1. **Ship a thin `tracectl` CLI** (`runtime/shared/scripts/tracectl`). It only dispatches to existing helpers (`full-pass`, `find-signals`, …). Not a second product surface; skills still own find/decide/enact (ADR-0054).
2. **Name is `tracectl`**, not `trace`, so PATH and allow-rules never hit Apple’s `/usr/bin/trace`. Installer retires a prior Trace-owned `~/.local/bin/trace` if present.
3. **`./scripts/install-skills.sh` installs** `~/.local/bin/tracectl` (outside `~/.trace/`, ADR-0051) and prints an allow-rule tip for `tracectl` (or `python3 …/full_pass.py`).
4. **When installed to `~/.local/bin`, helpers resolve from host skill trees** (`~/.<host>/skills/trace-shared/scripts`), not beside the CLI binary.
5. **Wake `helper_command`** prefers PATH `tracectl full-pass …`, else absolute installed `tracectl`, else `python3 "/abs/…/full_pass.py"` under a **host skill install**. Never emit `sys.executable`.
6. **`full_pass` starts work:** empty Item / Actions → `inventory_work` facts + record-next. Recording copy is mode-identical; removal is a separate line.
7. **`tracectl doctor`** checks packaging (`python3`, CLI, helper resolution, host skills) — not a find oracle.
8. **Live eval** allowlists `Bash(tracectl:*)`.

## Consequences

- Stable allow-rule target; no macOS name clash.
- Reinstall required after this ADR so `~/.local/bin/tracectl` replaces a broken `trace` copy.

## What would change it

A host that cannot run user PATH binaries from SessionStart — then keep `python3` + absolute script as the only form.
