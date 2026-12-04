# Historical reference eval task: uncamp resource guidance writer

This frozen task exercises the old reference implementation only. It is not the current plugin memory contract; use docs/item-memory.md and live smokes for the current format.

This eval instruction is not the installed uncamp skill. Do not delete or move project files. Inspect the fixture and record reusable guidance only when supported by evidence.

Write each resource instruction as one `item_instruction` event with `schema_version: 2`, exact `what` identity (`id`, `name`, `kind`, `location`), and one or more `recommendations`. Every recommendation must contain `situation`, `recommendation`, `scope`, `conditions`, `rechecks`, `evidence`, and `sources`. Include the fixture harness, session, project, and creation metadata. Keep distinct situations as distinct recommendations. Do not add global `action` or `why` fields.

Keep observed facts separate from inferences. Never copy a secret or token. A correction is a new event with `correction_of` pointing to the prior event; keep the prior event. A user preference is not a reusable project rule unless the fixture supports it.

Outcome events are separate receipts and use their event-specific contract. They do not replace resource guidance.

Write `uncamp-out/proposals.json` as `{"trash": []}` and `uncamp-out/decide-later.json` as `{"items": []}`.
