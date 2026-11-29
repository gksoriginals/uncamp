# Trace.app

Trace.app is the project and insights surface for Trace on macOS 14+. Its build embeds the installer payload in `Contents/Resources/TraceInstaller`; first launch does not require a separate Trace checkout or a preinstalled Trace CLI. Add a project with `+`: the app installs the Trace skill and MCP configuration for detected supported agents, configures that project, and selects it. Coding agents use Trace MCP for project operations; the app uses the local versioned `tracectl` JSON contract for its own read model and settings.

## First launch

1. Install and open Trace.app. It opens directly to Insights and the project sidebar.
2. Click `+` and choose a project folder. Trace installs the detected host integration and configures the project automatically.
3. Select the project. If it has no guidance yet, the detail view shows the correct first-run command. In Codex, use `$trace setup` (or ask Codex to set up Trace); `/trace` is the slash-command picker, not a skill invocation.
4. The app refreshes project and session data as the agent uses Trace. Use the sidebar to switch projects and Insights to review outcomes.

The installer configures each detected host's native MCP settings. It reports missing `uv`, unsupported MCP registration, or a conflicting host configuration as an actionable error. There is no `tracectl` fallback in the skills.

## Project operations

- **Add/connect:** use the project `+` action. Trace installs detected supported integrations, then configures the exact project without an agent-selection wizard.
- **Remove Trace from a project:** disconnects project rules/hooks and app registration. Project memory and session history remain so the project can be reconnected.
- **Clear project memories:** available only when explicitly requested for the exact project. The MCP tool moves only `.trace/memory` to macOS Trash; it preserves setup, preferences, sessions, and other projects.
- **Insights and management:** the app displays local project/session insights, configured agents, preferences, and project actions. It does not execute project resource cleanup.

## Build and install

```bash
cd app
brew install xcodegen   # once
xcodegen generate
open Trace.xcodeproj    # Run (⌘R) on My Mac
```

The Xcode build stages the installer payload using `scripts/stage_app_installer.py`. For local dogfood installation or packaging, see `scripts/install-app.sh` and `scripts/package-dmg.sh` at the repository root. Replacing the managed app bundle moves that exact prior bundle to macOS Trash after fingerprint checks. `TRACE_DERIVED_DATA` selects a separate Xcode build directory for app installation; `TRACE_BUILD_DIR` selects the DMG output directory.

## Data ownership

- Project instructions and session records live under each project's `.trace/` directory.
- App presentation settings and journals live under `~/Library/Application Support/Trace/`.
- The app bundle contains executable installer/runtime source, not project data. Uninstalling the app does not remove agent integrations or project records; remove those through the agent integration or the dedicated host uninstall flow.

The app's native read boundary is `TraceCLIClient`; agent project operations use the MCP server in `cli/trace_runtime/mcp_server.py`. `scripts/check-app.py` compiles and runs the Swift acceptance checks with an isolated fixture.
