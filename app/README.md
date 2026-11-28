# Trace.app

Trace.app is the first-run setup and ongoing project/insights surface for Trace on macOS 14+. Its build embeds the installer payload in `Contents/Resources/TraceInstaller`; first launch does not require a separate Trace checkout or a preinstalled Trace CLI. The app installs selected agent skills and MCP configuration, then configures selected projects. Coding agents use Trace MCP for project operations; the app uses the local versioned `tracectl` JSON contract for its own read model and settings.

## First launch

1. Install and open Trace.app. Setup detects Codex, Cursor, and Claude Code.
2. Select the agents and Trace workflows to install. `/trace` is always included because it provides setup, insights, clear-memory, and remove-project operations.
3. Select projects and guardrails, then choose **Save & Start**. Setup installs the agent integration and adds each project. An error remains visible in Setup so installation can be retried.
4. Restart selected agent clients when requested. In a project, invoke `/trace` for setup, guidance, insights, memory clearing, or removal. Use Trace.app for the project list and Insights.

The installer configures each host's native MCP settings. It reports missing `uv`, unsupported MCP registration, or a conflicting host configuration as setup errors rather than claiming the agent is connected. There is no `tracectl` fallback in the skills. The app can also copy a project-specific setup prompt for a coding-agent terminal/app when the agent must perform project setup itself.

## Project operations

- **Add/connect:** use Setup or the project `+` action. Select the agent integrations, then configure the exact project.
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
