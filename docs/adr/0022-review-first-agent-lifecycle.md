# ADR-0022: Agent-led review and evidence-backed proposals

Status: accepted for dogfood validation, 14 November 2026.

The user wants Trace to use the coding harness's project knowledge during ordinary resource events and to complete a comprehensive check across selected projects when Run is invoked. A memory note does not establish review coverage, and an artifact note is not a cleanup proposal. Prior app code wrote false completed insights and turned path-name hints into action cards.

Decision: the harness investigates project-work storage using its normal tools, relevant project memory and reusable local skills. Ordinary work reviews the resource that surfaced; explicit Run covers all selected projects. Memory records actual scope with completed/partial/failed coverage. A separate verified `cleanup_proposal` event carries the absolute target, evidence and reason; artifact events never authorize an app action. Project-specific paths and decisions stay in local memory. General procedures may become abstract local skills and are not hardcoded into Trace's portable skills. Run logs meaningful agent activity in the app database and displays recent details on Home. The app retains the selected-root, consent, Trash, journal and never-touch boundaries.

Alternatives rejected: a fixed scan on first exposure, path-name/age scoring, treating an agent turn as completed coverage, and copying project paths into shared skills. The harness chooses research and checks for the actual resource. Hooks remain lightweight change signals.

Consequences: old artifact notes no longer produce Execute cards. Existing memory remains readable. New proposal and review fields are optional v1 extensions. Where an integration cannot yet prove action safety or complete coverage, show an incomplete result and prevent the action. Home shows concise Run status only; raw transcripts append to `~/Library/Application Support/Trace/logs/`. Token usage is not shown. Project `.trace/` stays local via `.git/info/exclude`. Trace still does not set a token or time cap (firm rule). Validate end-to-end with agent, memory, action and UI checks before marking this ADR complete.
