# ADR-0021: Storage mark and transparent window controls

Status: accepted — owner correction, 14 November 2026.

The faceted purple mark resembled another product and the dark right rail gave actions inconsistent shapes and colors. Replace it with an original storage-stack/reclaim-path mark in forest, green and white, generated from editable native paths. Title Home Trace. Primary text is #F5F7F5; secondary is #D1D7D3.

Home, Run and Settings share a transparent horizontal group at top-right, on the native traffic-light row. Chat remains bottom-right. All share 36 pt rounded controls, medium-weight white symbols and a subtle green selected background. Busy Run retains its progress state. No rail container, border or tooltip. This supersedes the rail placement in ADR-0017/0019/0020. The fixed glow theme and safety behavior remain.

Verification: Release build passed and the replacement app is installed; previous products and installed bundle moved to Trash. Twelve existing safety tests pass. Computer use confirmed the Trace heading, controls and chat opening/closing. A clear intermediate screenshot showed the transparent controls and bottom-right Chat; the final capture was distorted, limiting final pixel-level alignment verification. All icon catalog sizes and the setup mark were regenerated from native paths and the 1024 px asset was visually inspected. Taste Pack validation passes. No skills or hooks changed.
