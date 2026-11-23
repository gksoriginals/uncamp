# ADR-0079: Separate canonical sources from skill packages

- **Status:** Accepted
- **Date:** 2026-11-24
- **Related:** [ADR-0014](0014-v1-install-unit.md), [ADR-0074](0074-one-hook-source-and-consolidated-shared-modules.md)

## Context

The `skills/` source directory mixed Agent Skill packages with the Python runtime, lifecycle hooks, installers, tests, and duplicated project-rule text. That made ownership unclear and required contributors to understand install output structure while editing canonical code. The installer already assembled a shared runtime plus skill packages for hosts and projects, so source separation can preserve the installed layout.

## Decision

Keep `skills/` for portable Agent Skill packages. Keep shared Python implementation, schemas, and runtime contracts in `runtime/shared/`; canonical host lifecycle adapters in `integrations/hooks/`; standalone project-rule text in `prompts/`; and installer and packaging tools in `scripts/`.

The manifest/bundle generator assembles these canonical sources into the existing installed shape: a `trace-shared` runtime beside selected skills. It packages prompt files inside `trace-shared/prompts/`. Project rules and generated host bundles retain their current contents, paths, and lifecycle behavior. Generated copies remain outputs; edits belong in canonical source folders.

## Consequences

- Each source area has a clear owner and generated skill/plugin copies are not treated as canonical code.
- The install manifest hashes the same runtime and skill payloads plus the extracted prompt files.
- Contributors use `python3 scripts/sync_plugins.py` to regenerate host bundles and `python3 -m unittest discover -s runtime/shared/tests -v` to run the runtime suite.
- Internal checkout paths change. The user-facing Trace behavior, project state format, CLI contracts, safety checks, and installed host/project bundle layout remain unchanged.
