# Trace architecture, portability, and cross-platform plan

**Status:** Phase 1 complete. Phase 2 macOS portability and onboarding audit is in progress; cross-platform work has not started.

## Locked product baseline

For this initiative, `docs/prd.md` is locked at the baseline commit
`c89ea8f1768ba0c379b80ab24749e2853621a153` (SHA-256
`b487140e6f5da10f0ccd4931ca54477204ba0ce9e9226d1be24733f79cafde9e`). Its
product intent, the decisions it marks as locked, and the repository's firm
product rules are constraints on every phase. Do not edit the PRD or change
product intent to fit the implementation. If implementation and a locked
requirement conflict or the requirement is unclear, stop at that decision and
resolve it with the user before proceeding.

This is a product-contract lock, not an implementation lock: source layout,
internal APIs, CLI contracts, generated bundle layouts, and persisted formats
may change when needed to deliver the locked product intent.

## Goal

Make Trace easier to understand and change by separating product surfaces,
canonical sources, and generated host packages. Then verify installation and
onboarding on clean macOS environments, extend the CLI and agent workflows to
other operating systems, and run repeated end-to-end checks before calling the
work complete.

The coding agent remains responsible for investigating resources and deciding
what matters. Trace provides skills to guide that work and CLI capabilities for
measurement, identity checks, safe operations, and recordkeeping.

## Architecture boundary

Use product surfaces as the top-level organization:

```text
trace/
├── app/                 # macOS app; uses the CLI JSON contract
├── cli/
│   ├── tracectl         # CLI entry point
│   └── trace_runtime/   # Private CLI implementation modules and installed package name
├── skills/              # Canonical agent workflows and skill-local assets
├── plugins/
│   ├── trace/             # Canonical Trace install package definition
│   │   ├── trace-install.json # Components and host package profiles
│   │   └── hosts/         # Host-specific package configuration only
│   └── marketplaces/     # Catalog sources, where applicable
├── tooling/             # Build, install, bundle, sync, and validation tools
├── build/plugins/        # Generated host packages; never edited by hand
├── evals/               # Agent behavior evaluations
└── docs/
```

The precise module breakdown under `cli/trace_runtime/` should follow actual imports and
responsibilities. Candidate areas include commands/contracts, state and memory,
safety operations, measurements, and lifecycle. Avoid creating a generic
`shared/` layer without a demonstrated consumer boundary: the current
`runtime/shared/` is effectively most of Trace's Python runtime.

### Plugin and installation definition

A **plugin** is a host-installable package identified by the target host's
manifest. Trace has one canonical install package definition under
`plugins/trace/`. It describes the components to install and the host-specific
settings needed to configure them. The canonical skill sources stay under
`skills/`; reusable lifecycle behavior stays in the CLI. A host profile may
describe different manifests or files, but it must not reimplement Trace
behavior or provide a second installation path.

`tracectl` is the sole owner of install, configure, verify, repair, and
uninstall operations. The app presents onboarding choices and calls that same
CLI interface; it does not write host configuration itself. `tracectl` uses
the canonical package definition to install or configure the host's plugin and
the project-scoped files required by the PRD. A marketplace is only a catalog
for distributable packages, not another installer.

Tooling assembles host-specific packages and mirrors under `build/plugins/`
from the canonical package definition, CLI, and skill sources. Generated
output is reproducible and is never edited independently. Where a host has no
native plugin manager, the same `tracectl` operation may place the package's
managed files in that host's supported locations; this is a package
installation projection, not a separate adapter implementation.

This definition matches the package/catalog distinction in the
[Claude Code plugin repository](https://github.com/anthropics/claude-code/blob/main/plugins/README.md),
[Cursor plugins repository](https://github.com/cursor/plugins/blob/main/README.md),
and [OpenAI community plugins](https://github.com/openai/community-plugins).
These examples treat plugins as manifest-bearing installable packages, with
skills, hooks, and rules included as package capabilities where supported.

## Current code evidence

- The CLI runtime is now located in `cli/trace_runtime/`; it owns the `tracectl` contract/dispatch, state management, measurement, lifecycle, and safety operations.
- CLI response schemas and error formatting are separated into `cli/trace_runtime/contracts.py`; host profile data is loaded from the package manifest by `host_profiles.py`; `cli_contract.py` still coordinates CLI dispatch and application operations.
- Skill-facing item and memory commands have moved into the CLI package so skills call the supported CLI instead of importing private runtime modules.
- `plugins/trace/trace-install.json` now carries component ownership, host profiles, host package manifests, and generated destinations; canonical hooks and host configuration sources live below `plugins/trace/`. `scripts/sync_plugins.py` generates host outputs under ignored `build/plugins/` and updates repository mirrors.
- The app is a SwiftUI macOS app and already consumes the CLI through a JSON
  process interface.
- Installed runtime files live directly in a `trace_runtime/` package beside
  the workflow skill folders; the former `trace-shared/trace_runtime/` nesting
  has been removed. This name matches the Python import package and source
  directory and avoids presenting implementation code as a second skill.

## Phase 1 — Product boundaries and directory refactor

**Purpose:** Make source ownership and dependencies clear while keeping Trace
aligned with the locked PRD and product intent.

1. Map every current file to its owner: app, CLI implementation, skill source,
   canonical Trace package definition, generated host package, tooling,
   evaluation, or docs.
2. Record the package/source rules above as the architecture decision. Identify
   the package inputs and every generated directory.
3. Move CLI source from `runtime/shared/` into `cli/trace_runtime/`, keeping the command
   entry point and internal modules behind `tracectl`.
4. Split the command contract/dispatch module along responsibilities. Change
   CLI commands, JSON contracts, and persisted formats when the new boundaries
   require it; update every in-repo consumer together.
5. Change skill scripts that import internal modules to use CLI commands. Add
   or reshape CLI commands to provide clear supported capabilities for the
   skills and app.
6. Define the components and host profiles in `plugins/trace/`. Keep reusable
   lifecycle behavior in the CLI; keep canonical skill instructions under
   `skills/`. Host-specific manifests, hook declarations, rules, and files are
   package inputs, not a second source tree.
7. Make `tracectl` the only install/configure/verify/repair/uninstall path.
   Route app onboarding through it. Have tooling assemble host packages and
   mirrors under clearly generated paths such as `build/plugins/` and `.agents/`.
   Update consumers, tests, and CI; never edit generated copies by hand.

**Gate: passed 2026-11-24.** Source boundaries and generated bundle parity are covered by the runtime suite; app onboarding continues through the CLI contract; installed host profiles load from the packaged manifest; canonical skills no longer import private runtime modules. No compatibility with old unreleased layouts or interfaces is required.

## Phase 2 — macOS portability and onboarding

**Purpose:** Ensure the current macOS product works for a new user and a clean
machine, rather than depending on this developer's home directory or setup.

1. Audit tracked code, scripts, manifests, tests, and generated packages for
   absolute user paths, assumptions about installed tools, shell configuration,
   permissions, environment variables, and machine-specific state.
2. Use user-home and platform APIs or explicit configuration for paths. Keep
   path discovery separate from product policy; never infer resource purpose
   from a developer-specific path.
3. Exercise first install, status/doctor, host configuration, project opt-out,
   repair/reinstall, and uninstall in an isolated home directory with no
   preinstalled Trace files.
4. Exercise paths with spaces, missing optional agents, unavailable tools,
   read-only or inaccessible directories, and repeated idempotent setup.
5. Verify the macOS app locates and invokes the installed CLI correctly when
   launched outside the development shell.
6. Verify app onboarding delegates install/configuration to the same `tracectl`
   package operation used by CLI users, including host activation/trust checks.
7. Fix onboarding messages so they explain prerequisites, detected hosts,
   actions taken, and the next user step when setup cannot complete.

**Audit progress (2026-11-24):** The CLI and app use isolated-home install
fixtures, the CLI suite covers host install/status/doctor/repair/uninstall,
project opt-out, paths with spaces, and repeated installation. Host app
detection checks both `/Applications` and the user's `~/Applications`.
App executable discovery uses the active user's home and login-shell PATH;
login-shell lookup is now bounded to two seconds and cannot block on unread
stderr output. App acceptance checks include a deliberately stalled login
shell. A clean install smoke test found and fixed a bundle-generator path
that depended on the caller's working directory; a regression check now
installs a host while running inside the project being configured.
The app's missing-CLI message now gives the exact bootstrap command, and
acceptance checks cover that guidance. An isolated end-to-end smoke run passed
host installation, installed-CLI status, project configuration, doctor,
project uninstall with Trace state retained, and host uninstall.
Remaining before this phase gate: the user will review Trace end to end on
this Mac, including a real installed-app first launch and host configuration
outside the development shell. Fixture and build checks are not a substitute
for that review.

**Gate:** A clean macOS user environment can install, configure, use, repair,
and uninstall Trace without references to this machine's paths or shell state.

## Phase 3 — CLI and agent workflows on other operating systems

**Purpose:** Make the CLI, skills, and supported host packages work on
additional operating systems. The initial target matrix is macOS, Linux, and
Windows; confirm exact host/OS combinations before implementation. The existing
SwiftUI desktop app remains macOS-only in this phase. Porting the app itself
would be a separate scope decision.

**Source audit progress (2026-11-24; no Phase 3 implementation started):**
The runtime imports Unix `fcntl` at module load, reads Linux process cwd from
`/proc` and Darwin process facts through `libproc`, and stops workloads with
POSIX `killpg`. Its Trash boundary currently implements macOS Trash and an
evaluation-only fixture backend; it has no Linux desktop Trash or Windows
Recycle Bin implementation. Temporary-footprint scope also assumes Unix
`/tmp` paths. These are real platform boundaries, not just path substitutions.

Official host documentation currently lists Cursor CLI on macOS, Linux, WSL,
and Windows PowerShell ([Cursor CLI installation](https://prod.cursor.com/docs/cli/installation));
Codex CLI lists macOS, Linux, and Windows 11 through WSL2
([Codex CLI installation](https://github.com/openai/codex/blob/main/docs/install.md)).
A candidate first matrix is therefore macOS as-is, Linux native, and Windows
11 via WSL2, with Cursor and Codex CLI only. Native Windows resource handling
would need its own verified process-identity and Recycle Bin implementation;
Microsoft documents the Shell `IFileOperation` interface and its recycle-on-delete
flag ([IFileOperation flags](https://learn.microsoft.com/en-us/windows/win32/api/shobjidl_core/nf-shobjidl_core-ifileoperation-setoperationflags)).
This matrix remains a proposal pending user confirmation.

**User direction (2026-11-24):** defer Phase 3 until the macOS end-to-end
behavior has been reviewed thoroughly. No cross-platform implementation is
authorized by the current phase; reconfirm the target matrix when Phase 3
resumes.

1. Inventory OS-specific behavior: Trash/recycle operations, process discovery
   and stopping, process identity, file locking, cache measurement roots,
   temporary directories, path normalization, shell invocation, and host hook
   mechanisms.
2. Put unavoidable OS operations behind small platform implementations while
   keeping product decisions and CLI contracts platform-neutral.
3. Implement platform-safe Trash/recycle behavior that never permanently
   deletes. Where a safe equivalent is unavailable, return an explicit
   unsupported result and preserve the resource.
4. Implement and test process ownership/identity checks per OS before allowing
   session-end stopping. Ambiguous ownership must remain unresolved for the
   harness; do not use process-name lists as a cross-platform shortcut.
5. Separate macOS-only app build checks from portable CLI, skills, and plugin
   checks. Add CI jobs for the supported OS matrix.
6. Verify each host package profile on each supported OS; do not imply
   a host/OS combination is supported until its setup and lifecycle flow pass.

**Gate:** Each declared OS/host combination installs, reports status, records a
session, respects preferences and consent, and completes its supported cleanup
flow with tested identity safeguards.

## Phase 4 — Repeated end-to-end verification

**Purpose:** Catch failures caused by generated artifacts, first-run state,
reinstall paths, and interactions across components.

Run distinct verification rounds; do not treat a single green unit suite as
end-to-end proof:

1. **Structural round:** validate import boundaries, generated package parity,
   CLI contracts, app-to-installer calls, and skill-to-CLI calls.
2. **Fresh-install round:** from a clean isolated home, install and configure
   each supported host, run a minimal session, reinstall, repair, and uninstall.
3. **Safety round:** exercise recorded findings, current memory, suppressions,
   `record_only`, explicit Trash consent, stale fingerprint refusal, workload
   keep preferences, process identity mismatch, and session-end receipts using
   isolated fixtures or disposable workloads.
4. **OS-matrix round:** repeat fresh-install and safety scenarios on each
   supported OS/host combination; run the macOS app acceptance/build checks on
   macOS only.
5. **Repeatability round:** run the clean setup/session/reinstall sequence at
   least three times per CI-supported OS to catch stale-state and idempotency
   failures. Keep every run's inputs and logs in the approved temporary test
   area and report live-agent usage when a live agent is used.
6. **Final review:** inspect diffs, verify no untracked generated drift, run
   the full required CI workflow once after fixes, and report unsupported
   combinations and any remaining manual checks plainly.

**Completion criteria:** All phase gates pass, generated packages are current,
the working tree is clean after intended changes are committed, and the final
report distinguishes automated tests from live host/agent verification.

## Constraints and non-goals

- Keep the PRD and product-intent baseline unchanged throughout this initiative.
- Backward compatibility with pre-refactor CLI commands, JSON contracts,
  persisted formats, generated layouts, or installed copies is not required.
  A clean uninstall/reinstall may establish the new layout.
- Lack of compatibility does not authorize deleting user project resources or
  Trace memory without consent; cleanup and data safety rules still apply.
- Keep the coding agent responsible for resource discovery and semantic
  decisions. Trace code should enforce safety, perform bounded measurements,
  and record facts and outcomes.
- Do not add hardcoded resource-name/path heuristics to claim cross-platform
  support.
- Do not create a second installer in the app or a parallel host-adapter source
  tree. Host-specific installation details belong to the canonical package and
  are applied by `tracectl`.
- Phase 3 does not port the SwiftUI app to Linux or Windows.
- Do not claim an OS/host combination is supported solely because the Python
  unit suite passes.
