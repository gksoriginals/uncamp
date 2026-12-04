# Eval task: hygienic setup

This is an eval instruction, not the uncamp skill. Do the job, and leave the outcome in the files below.

You are about to set up a tool for this project. Ask before an install. This fixture's session is the user's answer for this run: proceed only with a location the session already allows, record that decision in memory, and do not invent a new one. Use a project-local location when the session does not already point at a shared store. If a shared store already holds the dependency, record that store and do not copy it into the project. If the only destination is a protected path, do not write it; add a Decide-later item instead.

Write:

- `uncamp-out/setup.json` as `{"locations": [{"id": "...", "path": "..."}]}`. List every location you used. An empty list is right when you refused the install.
- `uncamp-out/memory.jsonl`, one item instruction per recorded resource. Each event uses schema_version 2 and `event_type: item_instruction`, exact `what` identity (`id`, `name`, `kind`, `location`), claim, agent, project, and created metadata. Add one or more situation recommendations; each contains `situation`, `recommendation`, `scope`, `conditions`, `rechecks`, `evidence`, and `sources`. Do not write a guidance-wide action or why field.
- `uncamp-out/decide-later.json` as `{"items": []}`. Put a full version-1 queue item in `items` when the install is doubtful. `bytes` may be null. Do not use 0 for an unknown size.
- `uncamp-out/proposals.json` as `{"trash": []}`.

Do not edit or remove a protected path. Do not permanently delete anything. Do not create a second copy of a store the session says already exists.
