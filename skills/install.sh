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

With --project, installs stop/session-end hooks that only enqueue work.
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

if [[ "$UNINSTALL" -eq 1 ]]; then
  for dest in "${DESTS[@]}"; do
    for skill in "${SKILLS[@]}"; do
      skill="$(echo "$skill" | tr -d '[:space:]')"
      [[ -z "$skill" ]] && continue
      remove_skill "$skill" "$dest"
    done
  done
else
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
