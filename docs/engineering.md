# Engineering guide

uncamp is a plugin for coding-agent harnesses. It has four parts:

1. **Skills** (`plugin/skills/`): when to use uncamp and how to reason. They describe principles, never resource-type lists. Edit them in place.
2. **Agent rule** (`rules/project-rule.md`): one always-on line that points the agent at the skills. Install writes it into each host's instructions file; `npm run sync` writes it into `plugin/rules/uncamp.mdc` and this repo's own `AGENTS.md`, `CLAUDE.md` and `.cursor/rules/uncamp.mdc`.
3. **MCP server** (`src/mcp/server.ts`, run as `uncamp mcp`): project configuration and protections, reusable guidance, exact task resource identities, agent-selected actions and verification, historical review, and path fingerprinting. It records project-native actions but does not execute them. See [MCP interface](mcp-interface.md).
4. **Harness-native UI and session-start context**: the agent shows everything in its own chat. Session-start context can pass the host conversation ID; no Stop hook is registered because host Stop events mark response boundaries, not completion of the user's objective. The always-on rule and session-end skill ask the agent to judge completion and review once before its final answer. The `uncamp` CLI installs, uninstalls and runs the MCP server.

Principle: the coding agent decides; uncamp's code only does mechanics. [The abstraction audit](abstraction-audit.md) lists every module and why it stays.

## Layout

```
rules/project-rule.md        the one-line agent rule (canonical)
plugin/skills/               the five skills (canonical; edit in place)
src/                         CLI, MCP server, install mechanics; src/scripts/sync.ts generates the files below
plugin/                      plugin package for all three hosts: skills/ (canonical) plus generated
                             .claude-plugin/, .codex-plugin/, .cursor-plugin/ manifests, .mcp.json,
                             mcp.json, rules/uncamp.mdc and README.md
.claude-plugin/marketplace.json   Claude Code marketplace for this repo (plugin source ./plugin)
.agents/plugins/marketplace.json  Codex marketplace for this repo (plugin source ./plugin)
```

`npm run sync` regenerates the plugin manifests, MCP config, Cursor rule, plugin README, both marketplace files and the managed rule blocks from `rules/` and `package.json`. CI runs `node dist/scripts/sync.js --check` and fails on drift, a stale generated file, or a skill that is missing or lacks its YAML frontmatter (`name` and `description`). The committed MCP entry runs `npx -y uncamp@<version> mcp`, so installing straight from the repo marketplace works once that version is on npm.

## Install

`uncamp install|uninstall [--host codex,claude,cursor] [--dry-run]` (`src/cli.ts`, `src/setup.ts`) copies the package to `~/.uncamp/runtime`, writes a local marketplace to `~/.uncamp-plugins/marketplace` (the plugin package with its MCP entry pinned to `node ~/.uncamp/runtime/dist/cli.js mcp`), and sets up each host.

### Install surfaces

Each host gets exactly what its plugin system does not already cover. Checked on Claude Code 2.1, Codex CLI 0.166 and the Cursor CLI (December 2026):

| Host | From the plugin | In the home folder | Why |
| --- | --- | --- | --- |
| Claude Code | skills, MCP server, session-start context (`claude plugin install uncamp@uncamp-local`) | rule in `~/.claude/CLAUDE.md` | a plugin cannot add always-loaded instructions |
| Codex | skills, MCP server, session-start context (`codex plugin add uncamp@uncamp-local`) | rule in `~/.codex/AGENTS.md` | same; Codex loads a plugin's skills, `.mcp.json` and hook definitions once the plugin is added |
| Cursor | session-start context (`~/.cursor/plugins/local/uncamp`) | MCP in `~/.cursor/mcp.json`, skills in `~/.cursor/skills`, rule in `~/.cursor/rules/uncamp.mdc` | the Cursor CLI does not load local plugins, so MCP, skills and the rule need home-folder copies |

Earlier versions also copied the skills into `~/.claude/skills` and `~/.agents/skills` and wrote `[mcp_servers.uncamp]` into `~/.codex/config.toml`; install lists and leaves those copies in place and removes that table when it upgrades. Install refreshes the runtime and plugin copies in place and lists stale entries. At most once per day, the SessionStart hook checks npm for a newer version and caches the result under `~/.uncamp/update-check.json`. By default it only nudges the agent to suggest `npx uncamp install`. `UNCAMP_AUTO_UPDATE=1` opts into a detached background install using the exact newer package version, limited to hosts listed in `~/.uncamp/install-manifest.json`; it never adds hosts. Marketplace-only installs without that manifest remain notification-only. The helper has a lock and reports completion/failure on a later session; it refreshes the cached version on success. `UNCAMP_DISABLE_UPDATE_CHECK=1` disables new checks and automatic update launches but does not cancel an update already running; network failures remain silent. A fresh host session may be needed to load refreshed plugin context. Uninstall removes host wiring, lists installer-owned paths that remain in place and releases them from manifest ownership. The former `UNCAMP_TRASH_ROOT` override has been removed.

Every host config file uncamp edits itself is backed up first (`*.uncamp-backup-<time>`); the `claude` and `codex` plugin commands edit their own settings. Uninstall removes only what install recorded in `~/.uncamp/install-manifest.json` and keeps project records. Host opt-outs are stored in `~/.uncamp/host-opt-outs.json` (`{"hosts":["cursor"]}`) and combined with `UNCAMP_DISABLED_HOSTS` (comma-separated, case-insensitive). Uninstall still runs for opted-out hosts. Host facts live in `src/setup.ts` and `src/install/hosts.ts`. v1 hosts are Claude Code, Codex and Cursor; Gemini CLI and Antigravity are later work.

## Per-project state

Canonical project resolution is shared across all operations. Linked worktrees use primary-checkout state; ordinary disk actions remain inside the selected checkout. Project opt-out overrides configuration.

- `preferences.json`: configured flag, harnesses and explicit user protections.
- `memory/<resource>.md`: current natural-language guidance.
- `memory/.history/<resource>.md/<hash>.md`: previous note text, only when it changes.
- `sessions/<session-id>.json`: noted identities, task decisions and completion results.

There is no global project index, persistent standing approval store, heuristic resource matching or separate outcome log. The CLI only installs, uninstalls and runs MCP. Existing legacy files stay untouched and are not migrated.

## Task flow

1. Capture each persistent task-created resource's identity through `record_resource_identity` and continue the task. Routine decisions may remain pending.
2. Before the final answer, reconcile task context and project leftovers with `review_recorded_resources`. The response includes a `current_task` section and historical `previous_sessions` by default; follow pagination to include earlier sessions, other agents and manual work. Note fresh identities, never replay history; leave unrelated resources alone.
3. Use the whole task's context, including changed consumers and user instructions. Refresh `list_resource_guidance`, read relevant situations, investigate gaps and record or revise decisions. Investigate earlier only when the task or safety requires it.
4. Perform researched native lifecycle actions with the agent's own tools and report the open-ended action, verification method and current evidence. uncamp records the report but does not independently perform or observe project actions. An unresolved report needs no invented decision.
5. Finish only after resources are resolved; missing evidence or contradictory live state blocks successful closure. Save reusable findings and lasting preferences as Markdown, not routine task decisions. Closure covers noted resources, not proof of exhaustive discovery; abrupt termination can prevent reconciliation.

Fingerprinting and retirement confirmation live in `trash.ts`; setup ownership and host installation are in `setup.ts` and `install/`. Project-native resource actions remain agent-owned. Atomic writes, locks, safe state paths, filesystem aliases and redaction are in `core.ts`. See [MCP](mcp-interface.md), [memory](item-memory.md) and [completion](cleanup-records.md).

## Validation

The source build removes obsolete emitted JavaScript whose owning TypeScript file no longer exists, so stale modules/tests cannot leak into packages or test discovery after a rewrite. This is generated code maintenance, not project-resource retirement.

`npm test`, `npm run test:acceptance`, `npm run check:sync`, `npm pack --dry-run`. Acceptance uses Python's standard library to exercise stdio MCP and simulated-HOME install/uninstall; macOS CI exercises install mechanics. Historical reference evals remain frozen historical checks, not current live acceptance. Live coding-agent smoke results must identify the exact local build and observed action/machine-state evidence.

## Automated npm releases

`.github/workflows/publish.yml` publishes after a **published, stable GitHub release**. Its tag must be exactly `v<package.json version>`, package/lockfile versions must match, and the release commit must be reachable from `main`. Drafts, prereleases, mismatched tags and ordinary pushes do not publish.

The workflow reuses Linux validation from `evals.yml` through `workflow_call`. macOS install coverage still runs for pushes and pull requests, but it does not gate npm publishing; this keeps a hosted macOS runner queue from blocking a release after its PR checks pass. Only after Linux validation passes does a clean Node 24 job install dependencies, verify generated files, build a tarball and publish that archive to the public npm registry with OIDC/provenance. The publishing job has `id-token: write`, does not restore dependency caches, and uses no npm token secret.

### One-time npm connection

In the `uncamp` package settings on npm, add a GitHub Actions trusted publisher:

- Organization/user: `gksoriginals`
- Repository: `uncamp`
- Workflow filename: `publish.yml` (not its full path)
- Environment: leave blank (the job does not use a GitHub environment)
- Allowed actions: enable direct `npm publish`, not only staged publishing

The workflow must already exist on GitHub. npm requires an authenticated package maintainer for this configuration; no credential belongs in the repository. A new connection must complete its first successful publish within two days or npm expires it. See [npm trusted publishing](https://docs.npmjs.com/trusted-publishers/).

### Release steps

1. Update the version with `npm version <version> --no-git-tag-version`, run `npm run sync`, and commit/push the version and generated files together.
2. Publish a GitHub release tagged `v<version>` targeting that commit on `main`. The workflow runs the release checks and publishes automatically. Creating a draft does nothing.
3. Check the workflow and `npm view uncamp version`. npm versions are immutable; a repeated publish of an existing version fails rather than replacing it.

For CI-only verification, run `gh workflow run publish.yml --ref main` with the default `publish: false`; manual dispatch uses `npm publish --dry-run`. To recover a missed release event, explicitly set `publish: true` and provide the exact release tag. The workflow checks GitHub for that existing release and requires it to be published, stable, and tagged exactly for the package version; its tagged commit must also be reachable from `main`. Both paths run the same validation jobs and publish from the same tarball using npm trusted publishing. Do not describe a dry run as a successful publication.

## Harness UI

There is no custom frontend, MCP App, HTML resource or UI dependency. The `resources` skill requests an inline recorded-resource table through `review_recorded_resources`. The coding agent renders Markdown in its own response; ordinary coding does not automatically open or dump a table. `presentation.ts` handles temporary text counters, while the existing MCP server emits plain tool titles and opt-in 🏕️ progress notifications.

Presentation instructions live at `plugin/skills/uncamp/presentation.md`. Memory editing uses the harness's own internal file/artifact editor. `prepareMemoryEdit` snapshots a baseline through the existing memory lock/history paths before opening. It does not watch or intercept direct editor saves; agent writes still use the existing hash and revision checks. No external editor, permanent telemetry or token cap is added.

Closed session records carry a successor task ID. The MCP connection caches lookup positions, while persisted successor links allow reconnects to follow a conversation seed without overwriting history or maintaining a separate registry. Explicit closed-task mutations fail. No-data completion is idle and does not create history. First setup uses the skill's native-memory/project-discovery assessment handoff; current chats may need restarting to load new rules/tools. The agent uses conversation context to decide when the requested objective is complete and runs the review once before its final answer; no response-boundary Stop hook repeats the review prompt. This relies on agent compliance and cannot cover abrupt exits.
