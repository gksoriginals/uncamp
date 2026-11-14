# ADR-0020: Luminous green atmosphere

The owner requested CleanMyMac-like glow while retaining Doctor Doom/Doomsday colors. This supersedes ADR-0019's flat/no-glow treatment, not its forest/steel palette or activity-first layout.

Use static diffuse green radial lighting over charcoal, subtly illuminated panel fills/rims, and restrained primary-control bloom. Keep text-bearing surfaces mostly opaque, preserve contrast and respect Reduce Transparency. No animated wallpaper, periodic glow timers, heavy live blur, purple, character artwork or extra decoration. Navigation, checklist, activity pagination, row expansion and consent behavior remain unchanged.

Verify the Release build, text contrast in both appearances, and the installed Home/Ask controls through computer use. The separate skills lifecycle proposal is read-only brainstorming and is not implemented in this UI batch.

Follow-up owner decision: one fixed Forest / Steel glow theme. No Light/Dark/System picker or OS-dependent palette. Main, Settings and review windows use the same appearance; the old persisted appearance value is ignored for compatibility.

## Installed verification

Release build succeeded and replaced the installed app, with previous products and app bundle moved to Trash. Computer use observed populated Home (five outcomes and Show more), Settings with no Appearance section, and chat with no global scope picker. Screenshot capture was distorted, so full visual finish is not verified. Twelve existing shared safety tests pass. Sampled primary and secondary body text contrast against solid surfaces, selected rows and peak green illumination exceeds 4.5:1 (lowest 4.60:1); semantic accents are not approved as body text on illuminated backgrounds. This is not a complete accessibility audit. No skills or hooks changed in this presentation batch.
