#!/usr/bin/env bash
# Install Trace skills into host skill folders (whole-agent default).
# Product skills: hygienic-setup, session-end-cleanup, memory-writer.
# trace exposes the shared Item / Actions table.
# With --project, also write the rule line and the default hooks (ADR-0014).
set -euo pipefail

ROOT="$(cd "$(dirname "$0")" && pwd)"
PROJECT=""
DRY=0
HOST="all"
SKILLS_CSV=""
UNINSTALL=0
OPT_OUT=0
PROJECT_MODE="standard"

usage() {
  cat <<EOF
Usage: ./skills/install.sh [--project DIR] [--host cursor|codex|claude|antigravity|all] [--skills a,b,c] [--mode local|standard] [--dry-run]
       ./skills/install.sh --uninstall [--project DIR] [--host ...]
       ./skills/install.sh --opt-out --project DIR

Copies Trace Agent Skills into host folders:
  cursor      → ~/.cursor/skills
  codex       → ~/.agents/skills
  claude      → ~/.claude/skills
  antigravity → ~/.gemini/antigravity/skills and .agents/skills
  all         → cursor and codex (default; matches the app)

Also installs the thin CLI → ~/.local/bin/tracectl (not macOS /usr/bin/trace).
Run \`tracectl doctor\` afterward. Prefer harness allow-rule for \`tracectl\`.

With --project, installs lifecycle hooks and a project-local .trace/bin/tracectl.
--mode standard (default) also writes AGENTS.md / CLAUDE.md / .cursor/rules.
--mode local writes only hooks, .trace/, and .git/info/exclude (no tracked rules).
--opt-out removes that project's rule and hooks and records .trace/opt-out.
EOF
}

while [[ $# -gt 0 ]]; do
  case "$1" in
    --project) PROJECT="${2:-}"; shift 2 ;;
    --host) HOST="${2:-}"; shift 2 ;;
    --skills) SKILLS_CSV="${2:-}"; shift 2 ;;
    --mode) PROJECT_MODE="${2:-}"; shift 2 ;;
    --dry-run) DRY=1; shift ;;
    --uninstall) UNINSTALL=1; shift ;;
    --opt-out) OPT_OUT=1; shift ;;
    -h|--help) usage; exit 0 ;;
    *) echo "Unknown arg: $1" >&2; usage; exit 2 ;;
  esac
done

DEFAULT_SKILLS=(hygienic-setup session-end-cleanup memory-writer trace)
if [[ -n "$SKILLS_CSV" ]]; then
  IFS=',' read -r -a SKILLS <<< "$SKILLS_CSV"
else
  SKILLS=("${DEFAULT_SKILLS[@]}")
fi

case "$HOST" in
  cursor)      DESTS=("$HOME/.cursor/skills") ;;
  codex)       DESTS=("$HOME/.agents/skills") ;;
  claude)      DESTS=("$HOME/.claude/skills") ;;
  antigravity) DESTS=("$HOME/.agents/skills") ;;
  all)         DESTS=("$HOME/.agents/skills" "$HOME/.cursor/skills") ;;
  *) echo "Unknown --host: $HOST (use cursor|codex|claude|antigravity|all)" >&2; exit 2 ;;
esac

trash_existing() {
  [[ ! -e "$1" ]] || python3 "$ROOT/trash_existing.py" "$1"
}

copy_skill() {
  local name="$1" dest_root="$2"
  local src="$ROOT/$name"
  local dest="$dest_root/$name"
  if [[ ! "$name" =~ ^[a-z][a-z0-9-]*$ ]]; then
    echo "Invalid skill name: $name" >&2
    exit 2
  fi
  if [[ ! -d "$src" ]]; then
    echo "missing skill: $src" >&2
    exit 1
  fi
  if [[ "$DRY" -eq 1 ]]; then
    echo "would copy $src -> $dest"
    return
  fi
  mkdir -p "$dest_root"
  trash_existing "$dest"
  mkdir -p "$dest"
  python3 - "$src" "$dest" <<'COPY'
import shutil, sys
shutil.copytree(sys.argv[1], sys.argv[2], dirs_exist_ok=True,
                ignore=shutil.ignore_patterns('__pycache__', '*.pyc', 'tests'))
COPY
  echo "installed $name -> $dest"
}

remove_skill() {
  local name="$1" dest_root="$2"
  local dest="$dest_root/$name"
  if [[ ! "$name" =~ ^[a-z][a-z0-9-]*$ ]]; then
    echo "Invalid skill name: $name" >&2
    exit 2
  fi
  if [[ "$DRY" -eq 1 ]]; then
    echo "would remove $dest"
    return
  fi
  trash_existing "$dest"
  echo "removed $dest"
}

if [[ "$OPT_OUT" -eq 1 ]]; then
  if [[ -z "$PROJECT" ]]; then
    echo "--opt-out needs --project" >&2
    exit 2
  fi
  python3 "$ROOT/install_project.py" --project "$PROJECT" --opt-out
  echo "Done. This project is opted out. Host skill folders were left in place."
  exit 0
fi

REPO_ROOT="$(cd "$ROOT/.." && pwd)"
MARKETPLACE_SRC="$REPO_ROOT/plugins/marketplaces/trace"
# Keep outside `~/.trace/` so installer Trash is not blocked as Trace state (ADR-0051).
MARKETPLACE_DEST="$HOME/.trace-plugins/marketplace"

sync_plugin_marketplace() {
  if [[ ! -d "$MARKETPLACE_SRC/hooks" ]]; then
    echo "missing Trace plugin marketplace: $MARKETPLACE_SRC" >&2
    return 1
  fi
  if [[ "$DRY" -eq 1 ]]; then
    echo "would sync plugin marketplace -> $MARKETPLACE_DEST"
    return 0
  fi
  mkdir -p "$HOME/.trace"
  trash_existing "$MARKETPLACE_DEST"
  mkdir -p "$MARKETPLACE_DEST"
  python3 - "$MARKETPLACE_SRC" "$MARKETPLACE_DEST" <<'COPY'
import shutil, sys
from pathlib import Path
src, dest = Path(sys.argv[1]), Path(sys.argv[2])
shutil.copytree(src, dest, dirs_exist_ok=True,
                ignore=shutil.ignore_patterns('__pycache__', '*.pyc'))
COPY
  echo "synced plugin marketplace -> $MARKETPLACE_DEST"
}

# Thin PATH CLI so wake/agents can call `tracectl full-pass` (stable allow-rule).
# Named tracectl — macOS ships /usr/bin/trace. Keep outside ~/.trace/ (ADR-0051).
TRACE_CLI_SRC="$ROOT/shared/scripts/tracectl"
TRACE_CLI_DEST="$HOME/.local/bin/tracectl"
TRACE_CLI_LEGACY="$HOME/.local/bin/trace"

install_trace_cli() {
  if [[ ! -f "$TRACE_CLI_SRC" ]]; then
    echo "missing Trace CLI source: $TRACE_CLI_SRC" >&2
    return 1
  fi
  if [[ "$DRY" -eq 1 ]]; then
    echo "would install Trace CLI -> $TRACE_CLI_DEST"
    return 0
  fi
  mkdir -p "$(dirname "$TRACE_CLI_DEST")"
  # Retire the short name if we installed it (clashes with /usr/bin/trace).
  if [[ -f "$TRACE_CLI_LEGACY" ]] && grep -q 'TRACE_CLI_MARKER\|trace-helpers' "$TRACE_CLI_LEGACY" 2>/dev/null; then
    trash_existing "$TRACE_CLI_LEGACY"
    echo "removed legacy Trace CLI $TRACE_CLI_LEGACY (use tracectl)"
  fi
  if [[ -e "$TRACE_CLI_DEST" ]] && ! grep -q 'TRACE_CLI_MARKER\|trace-helpers' "$TRACE_CLI_DEST" 2>/dev/null; then
    echo "Existing non-Trace binary left unchanged: $TRACE_CLI_DEST" >&2
    return 0
  fi
  trash_existing "$TRACE_CLI_DEST"
  cp "$TRACE_CLI_SRC" "$TRACE_CLI_DEST"
  chmod +x "$TRACE_CLI_DEST"
  echo "installed Trace CLI -> $TRACE_CLI_DEST"
  if ! command -v tracectl >/dev/null 2>&1; then
    echo "Note: add \$HOME/.local/bin to PATH so \`tracectl full-pass\` resolves (wake prefers it)." >&2
  fi
  echo "Allow-rule tip: permit \`tracectl\` (or python3 …/trace-shared/scripts/full_pass.py). Never \`trace\` (macOS) or Homebrew python3.x."
}

remove_trace_cli() {
  for dest in "$TRACE_CLI_DEST" "$TRACE_CLI_LEGACY"; do
    if [[ -f "$dest" ]] && grep -q 'TRACE_CLI_MARKER\|trace-helpers' "$dest" 2>/dev/null; then
      if [[ "$DRY" -eq 1 ]]; then
        echo "would remove Trace CLI $dest"
      else
        trash_existing "$dest"
        echo "removed Trace CLI $dest"
      fi
    fi
  done
}

install_cursor_local_plugin() {
  local dest="$HOME/.cursor/plugins/local/trace"
  local src="$REPO_ROOT/plugins/cursor"
  if [[ ! -d "$src/.cursor-plugin" ]]; then
    echo "missing Cursor plugin bundle: $src" >&2
    return 1
  fi
  if [[ "$DRY" -eq 1 ]]; then
    echo "would install Cursor local plugin -> $dest"
    return 0
  fi
  mkdir -p "$(dirname "$dest")"
  trash_existing "$dest"
  mkdir -p "$dest"
  python3 - "$src" "$dest" <<'COPY'
import shutil, sys
from pathlib import Path
src, dest = Path(sys.argv[1]), Path(sys.argv[2])
for name in (".cursor-plugin", "hooks", "rules"):
    part = src / name
    if part.is_dir():
        shutil.copytree(part, dest / name, dirs_exist_ok=True,
                        ignore=shutil.ignore_patterns('__pycache__', '*.pyc'))
COPY
  echo "installed Cursor local plugin -> $dest"
}

register_codex_plugin() {
  if [[ "$DRY" -eq 1 ]]; then
    echo "would register Codex plugin trace@trace-local"
    return 0
  fi
  if command -v codex >/dev/null 2>&1; then
    codex plugin marketplace add "$MARKETPLACE_DEST" >/dev/null 2>&1 || true
    if codex plugin add "trace@trace-local" >/dev/null 2>&1; then
      echo "installed Codex plugin trace@trace-local"
    else
      echo "Codex marketplace synced; enable trace@trace-local via /plugins if not already on." >&2
    fi
  else
    echo "codex CLI not found; marketplace copied to $MARKETPLACE_DEST" >&2
  fi
}

register_claude_plugin() {
  if [[ "$DRY" -eq 1 ]]; then
    echo "would reinstall Claude plugin trace@trace-local (version bump refresh)"
    return 0
  fi
  if command -v claude >/dev/null 2>&1; then
    claude plugin marketplace add "$MARKETPLACE_DEST" --scope user >/dev/null 2>&1 || true
    # Claude caches by plugin version; uninstall+install after marketplace sync
    # so hook path / version bumps are not stuck on an old 1.0.0 cache (ADR-0056).
    claude plugin uninstall "trace@trace-local" --scope user >/dev/null 2>&1 || true
    if claude plugin install "trace@trace-local" --scope user >/dev/null 2>&1; then
      echo "installed Claude plugin trace@trace-local"
    elif claude plugin update "trace@trace-local" --scope user >/dev/null 2>&1; then
      echo "updated Claude plugin trace@trace-local"
    else
      echo "Claude marketplace synced; run: claude plugin uninstall trace@trace-local && claude plugin install trace@trace-local --scope user" >&2
    fi
  else
    echo "claude CLI not found; marketplace copied to $MARKETPLACE_DEST" >&2
  fi
}

remove_cursor_local_plugin() {
  local dest="$HOME/.cursor/plugins/local/trace"
  if [[ "$DRY" -eq 1 ]]; then
    echo "would remove $dest"
    return 0
  fi
  trash_existing "$dest"
  echo "removed $dest"
}

remove_codex_claude_plugins() {
  if [[ "$DRY" -eq 1 ]]; then
    echo "would remove Codex/Claude Trace plugins and $MARKETPLACE_DEST"
    return 0
  fi
  if command -v codex >/dev/null 2>&1; then
    codex plugin remove "trace@trace-local" >/dev/null 2>&1 || true
    codex plugin marketplace remove "trace-local" >/dev/null 2>&1 || true
  fi
  if command -v claude >/dev/null 2>&1; then
    claude plugin uninstall "trace@trace-local" >/dev/null 2>&1 || true
    claude plugin marketplace remove "trace-local" >/dev/null 2>&1 || true
  fi
  trash_existing "$MARKETPLACE_DEST"
  echo "removed Codex/Claude Trace plugin marketplace"
}

install_host_plugins() {
  case "$HOST" in
    cursor)
      install_cursor_local_plugin
      ;;
    codex)
      sync_plugin_marketplace && register_codex_plugin
      ;;
    claude)
      sync_plugin_marketplace && register_claude_plugin
      ;;
    all)
      install_cursor_local_plugin
      sync_plugin_marketplace
      register_codex_plugin
      register_claude_plugin
      ;;
  esac
}

remove_host_plugins() {
  case "$HOST" in
    cursor)
      remove_cursor_local_plugin
      ;;
    codex|claude)
      remove_codex_claude_plugins
      ;;
    all)
      remove_cursor_local_plugin
      remove_codex_claude_plugins
      ;;
  esac
}

if [[ "$UNINSTALL" -eq 1 ]]; then
  for dest in "${DESTS[@]}"; do
    for skill in "${SKILLS[@]}"; do
      skill="$(echo "$skill" | tr -d '[:space:]')"
      [[ -z "$skill" ]] && continue
      remove_skill "$skill" "$dest"
    done
    if [[ "$DRY" -eq 0 ]]; then
      trash_existing "$dest/trace-shared"
    else
      echo "would remove $dest/trace-shared"
    fi
  done
  remove_host_plugins
  remove_trace_cli
  if [[ "$DRY" -eq 0 && -f "$HOME/.trace/skills_source.txt" ]]; then
    rm -f "$HOME/.trace/skills_source.txt"
  fi
else
  if [[ "$DRY" -eq 0 ]]; then
    python3 -B "$REPO_ROOT/scripts/sync_plugins.py" --bundles-only
  fi
  for dest in "${DESTS[@]}"; do
    if [[ "$DRY" -eq 0 ]]; then
      mkdir -p "$dest"
      trash_existing "$dest/trace-shared"
      python3 - "$ROOT/shared" "$dest/trace-shared" <<'COPY'
import shutil, sys
shutil.copytree(sys.argv[1], sys.argv[2], ignore=shutil.ignore_patterns('__pycache__', '*.pyc', 'tests'))
COPY
      # Retire the Trace-owned generator; its output/history is not removed.
      if [[ -f "$dest/prepare-home/SKILL.md" ]] && grep -q 'name: trace-prepare-home' "$dest/prepare-home/SKILL.md"; then
        trash_existing "$dest/prepare-home"
      fi
      for stale in ask-trace decide-later attribution; do
        if [[ -d "$dest/$stale" ]]; then
          trash_existing "$dest/$stale"
        fi
      done
    fi
    for skill in "${SKILLS[@]}"; do
      skill="$(echo "$skill" | tr -d '[:space:]')"
      [[ -z "$skill" ]] && continue
      copy_skill "$skill" "$dest"
    done
  done
  if [[ "$DRY" -eq 0 ]]; then
    mkdir -p "$HOME/.trace"
    echo "$ROOT" > "$HOME/.trace/skills_source.txt"
  fi
  install_host_plugins
  install_trace_cli
  if [[ "$DRY" -eq 0 ]]; then
    for dest in "${DESTS[@]}"; do
      python3 - "$ROOT" "$dest" "$HOST" "$SKILLS_CSV" "${SKILLS[@]}" <<'MANIFEST'
import sys
from pathlib import Path
source, dest = map(Path, sys.argv[1:3])
sys.path.insert(0, str(source))
from shared.install_manifest import write_manifest
command = ["bash", str(source / "install.sh"), "--host", sys.argv[3]]
if sys.argv[4]:
    command.extend(["--skills", sys.argv[4]])
write_manifest(source, dest, sys.argv[5:], command)
MANIFEST
    done
  fi
fi

if [[ "$DRY" -eq 0 && ( "$HOST" == "cursor" || "$HOST" == "all" ) ]]; then
  command_path="$HOME/.cursor/commands/trace.md"
  if [[ "$UNINSTALL" -eq 1 ]]; then
    if [[ -f "$command_path" ]] && grep -q '^# Trace command' "$command_path"; then
      trash_existing "$command_path"
    fi
  elif [[ ",${SKILLS[*]}," == *trace* ]]; then
    mkdir -p "$(dirname "$command_path")"
    if [[ -e "$command_path" ]] && ! grep -q '^# Trace command' "$command_path"; then
      echo "Existing non-Trace command left unchanged: $command_path" >&2
    else
      cat > "$command_path" <<'COMMAND'
# Trace command

Use the installed trace skill to show the current project's Item / Actions table. Read full item memory before discussing or saving corrections. Respect project opt-out and the shared item-memory contract. This command does not execute cleanup.
COMMAND
    fi
  fi
fi

if [[ -n "$PROJECT" ]]; then
  args=(python3 "$ROOT/install_project.py" --project "$PROJECT" --host "$HOST" --mode "$PROJECT_MODE")
  if [[ "$UNINSTALL" -eq 1 ]]; then
    args+=(--uninstall)
  fi
  if [[ "$DRY" -eq 1 ]]; then
    args+=(--dry-run)
  fi
  "${args[@]}"
fi

echo "Done. Skills work with the app closed. The native app is unchanged: app/README.md."
