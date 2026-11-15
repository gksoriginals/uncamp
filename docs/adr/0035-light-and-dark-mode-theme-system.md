# ADR 0035: Developer Neutral Light and Dark Theme with Glowing Dr Doom Accents

## Context
Trace was previously using a dark olive-green washed canvas (`#101413`) with heavy radial green glow fields (`RadialGradient` opacity 0.48 spanning 90% of the screen width). For a developer tool, this green haze felt too consumer/gaming-oriented and made the dark mode murky rather than crisp and legible.

The user required:
1. True neutral dark mode and light mode suitable for developers.
2. Background in dark mode must be sleek neutral dark/charcoal/black, NOT green.
3. Background in light mode must be clean neutral crisp off-white/gray, NOT green.
4. The electric green, black, and glowing Dr Doom theme is reserved strictly for card borders, icons, status elements, and interactive action buttons.
5. In dark mode, primary texts use crisp pure white (`#FFFFFF`); in light mode, primary texts use crisp pure black (`#000000`).
6. Settings provide an Appearance picker with `System (Default)`, `Light`, and `Dark`.

## Decision
1. **Background Tokens**:
   - `TraceColor.canvas`: `#F8F9FA` in Light Mode, `#0E1013` in Dark Mode (pure neutral dark, zero green wash).
   - `TraceAmbientBackground`: Stripped of ambient radial gradients. Pure clean canvas background.
   - `WindowChromeConfigurator`: Synchronizes `window.backgroundColor` with dynamic `NSColor` matching canvas.
2. **Surface & Card Tokens**:
   - `TraceColor.surface`: `#FFFFFF` in Light Mode, `#16181D` in Dark Mode.
   - `TraceColor.elevated`: `#EDF0F2` in Light Mode, `#202228` in Dark Mode.
   - `TraceGlassCard` & `TracePanelSurface`: Render neutral dark surfaces bordered by flowing Dr Doom imperial emerald gradients (`#17A058` -> `#0E6E3B` -> `#14924F` in dark mode) with a soft outer green glow (`TraceColor.glow`).
3. **Bespoke Minimalist Glyphs (Zero Border Boxes)**:
   - All icons are bare vector glyphs with no enclosing border boxes.
   - `TraceDecisionGlyph`: Minimalist diamond decision junction (replaces generic bell).
   - `TraceTuneGlyph`: Precision dual-rail developer tuning calipers (replaces generic gear).
   - `TraceScanGlyph`: Opposing orbital radar sweep scanner (replaces generic clockwise reload arrow).
   - `TraceBeaconGlyph`: Minimalist diamond radar vertex (replaces consumer sparkles ✨).
   - `TraceInitializeGlyph`: Interlocking circuit connector (replaces cartoon bolt ⚡️).
   - `TraceEditGlyph`: Angled precision stylus cursor (replaces template pencil).
   - `TraceMemoryLedgerGlyph`: Layered data ledger plates (replaces template document page).
4. **Buttons & Interactive Accents**:
   - `TraceGlowingButtonStyle`: Action buttons (`Configure Trace`, `Save & Start`) feature flowing Dr Doom emerald gradients, crisp white typography, and deep green glow.
5. **Text Legibility**:
   - `TraceColor.textPrimary`: Pure black `#000000` in light mode; pure white `#FFFFFF` in dark mode.
   - `TraceColor.textSecondary`: Crisp slate `#525866` in light mode; crisp light cool gray `#9DA4AF` in dark mode.

## Consequences
- The interface feels distinctly professional, high-contrast, and tailored for developers.
- Dark mode is cleanly dark without any green fog.
- The Dr Doom green and black aesthetic gives signature identity without compromising readability.
