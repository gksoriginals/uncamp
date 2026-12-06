# Harness-native UX validation — 5 December 2026

## Final implementation

Version 0.4.0 has no MCP App panel, custom frontend, HTML resource, UI dependency, separate editor or background UI service. The owner rejected the panel experiment after seeing it; its source, bridge fixture, build additions and dependencies were removed before publication. Browser results from that experiment are not evidence for the final product. Taste was not used for implementation and its Pack was not modified.

The resources skill shows status records as an inline Markdown table on explicit request or harness command (Claude Code: `/uncamp:resources`). This is a harness skill command, not an `uncamp` binary subcommand. The original 14 MCP tools remain. Ordinary coding does not automatically open or dump a resource table; cleanup can still report concise outcomes.

Tool titles carry 🏕️. Hosts supplying a progress token receive short 🏕️ progress notifications around substantive requests. These describe request progress, not a claim that a resource was handled. The agent is separately instructed to emit visible narrative milestones; that instruction can still be missed. No private thinking is exposed or controlled.

`read_resource_guidance` with `for_edit: true` preserves a current baseline revision and returns the canonical path/hash plus internal-editor guidance. Historical revisions cannot be prepared for editing. Agent saves retain current-hash/revision checks; direct file saves from a host's internal editor have that editor's concurrency semantics. There is no watcher. Status/finish responses provide temporary in-memory argument/handler-result text estimates, with explicit exclusions and `trace_total_tokens: null`.

## Local checks

| Check | Result |
| --- | --- |
| `npm test` | 63/63, no skips |
| `npm run test:acceptance` | 23/23; includes macOS Trash, stdio MCP, opt-outs, installation and new native UX contracts |
| `npm run check:sync` | passed; five portable skills and generated host surfaces |
| Evaluator checker unit checks | 30/30 |
| Stub / frozen reference fixtures | passed; infrastructure/historical evidence, not live product qualification |
| `npm pack --dry-run --json` | 0.4.0, 33 files, 37,690 bytes at check time; resources skill included, panel assets and emitted tests excluded |
| `git diff --check` | passed |

Existing safety, keep, protected-path, fingerprint, concurrency and Trash expectations were retained. The tool enumeration remains the original 14. The discarded UI-resource assertions and formatter test were replaced by tests for final edit preparation, no UI resource capability/metadata, opt-in 🏕️ progress, baseline revisions, refused historical edits and diagnostic scoping. No failed lifecycle or safety expectation was weakened. The formatter and frontend were intentionally removed because the coding agent now generates inline tables itself.

## Limited fresh-agent evidence

Exactly two fresh Claude Code sessions were used: the initially authorized one and one additional session explicitly authorized by the owner. Both used the copied checkout plugin, local MCP, hooks disabled and unrelated settings excluded. No additional agent run followed the final inline-only correction.

| Observation | First session | Additional session |
| --- | --- | --- |
| Correct guidance updated with previous revision retained | pass | pass |
| No lifecycle action or external editor launched | pass | pass |
| 🏕️ in final response | pass | pass |
| Partial estimate labeled; full trace total unavailable | pass | pass |
| Full memory file link in fallback | missed | pass after clearer instructions |
| Narrative 🏕️ before substantive tool activity | missed | missed |

Both sessions exercised the preceding prototype API before the owner removed the panel. They inform the final presentation instructions but do not constitute an end-to-end pass for the final resources command or `for_edit` flow. The final native progress mechanism was added afterward and is verified by local protocol tests, not another model session. The first development checker accepted any 🏕️ final text as activity; a stricter observation separates narrative progress before tools and records the failure. The reusable diagnostic runner now exits unsuccessfully when checks fail rather than hiding this in JSON.

Local evidence: `build/harness-ux-smoke-20261205-102948/` and `build/harness-ux-smoke-20261205-104418/`. The additional run's memory link and labeled footer were inspected. An internal-editor open request for the first fixture note returned `queued`; this verifies the available opening route, not actual editing/rendering in a newly installed host. No global installation was changed.

## Measurement and qualification limits

The diagnostic estimates observed MCP argument/handler-result Unicode characters divided by four once per call. Scope is the current connection and project/session ID. It excludes display envelopes, complete loaded instructions, schemas, progress prose, reasoning, replay and host usage. It is neither billed tokens nor total tokens burned by uncamp activity. Reconnection resets counters. Whole-session usage, where present in eval transcripts, is not reattributed as uncamp cost. No money estimate, token cap, telemetry collector or permanent usage ledger is introduced.

Narrative progress remains an instruction-following gap. Native 🏕️ progress only displays when the host requests/renders it; titles and Markdown remain the portable baseline. The final resources command and internal-editor interaction still need owner testing in the actual supported hosts. No additional quota was spent claiming those checks. Broader Codex/Cursor reliability, native lifecycle qualification and prior bookkeeping gaps remain outside this sample; no release-wide qualification is claimed.

## Emoji scope correction (0.4.1)

User correction: reserve occasional camp updates for actual resource review, cleanup and memory operations, not developing or publishing uncamp. Removed markers from every tool title, completion notification and diagnostic footer. Opening MCP progress remains opt-in; narrative instructions skip redundant reads and bookkeeping. Acceptance assertions now verify plain titles and a single opening marker rather than requiring repeated markers. No additional model session was run.
