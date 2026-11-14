# ADR-0018: Show each UI fact once

## Context and decision

The owner requested removal of the bright right-rail separator, all app tooltip/help text, repeated empty-state messages, and icons/text that merely repeat another label.

Remove the rail divider; retain its surface color and existing position. Home metrics and section labels use text without redundant category icons. Keep functional navigation and disclosure icons. An empty decision section is just its heading and count; no repeated no-pending message/checkmark or empty-body divider. Zero-outcome activity also uses its heading/count without an extra empty-state message. Keep the checklist and collapsed table behavior for populated data.

Remove the second busy spinner, repeated Add-agent captions, repeated skill subheadings, duplicate category On/Off copy and the instructional Ask greeting. Real probe results, errors, source uncertainty, actionable selection counts, accessible names and explicit permission/provider/Trash disclosures remain. Category state remains available through its checkbox appearance and accessibility value. No cleanup, install, session or storage contracts change. This refines the empty-state presentation in ADR-0017 without changing its design language.

The owner also rejected a separate send-button row beneath the chat input. Place Send inside the input at the bottom right, reserve text space for it, and start at one line. Show the lower action row only for actual agent escalation/Stop actions. Preserve Enter-to-send, empty-input disabling, retrieval state and explicit provider consent.
