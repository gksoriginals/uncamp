#!/usr/bin/env bash
# Compatibility entrypoint. tracectl owns the installer implementation.
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
PYTHON_BIN="${PYTHON:-python3}"
ARGS=()
COMMAND=init
while [[ $# -gt 0 ]]; do
  case "$1" in
    --uninstall) COMMAND=uninstall; shift ;;
    --opt-out) COMMAND=opt-out; shift ;;
    --skills) shift 2 ;;
    *) ARGS+=("$1"); shift ;;
  esac
done
if [[ "$COMMAND" == opt-out ]]; then
  PROJECT=""
  for ((i=0; i<${#ARGS[@]}; i++)); do
    if [[ "${ARGS[$i]}" == --project ]]; then PROJECT="${ARGS[$((i+1))]}"; fi
  done
  [[ -n "$PROJECT" ]] || { echo "--opt-out needs --project" >&2; exit 2; }
  exec "$PYTHON_BIN" "$ROOT/scripts/install_project.py" --project "$PROJECT" --opt-out
fi
exec "$PYTHON_BIN" "$ROOT/runtime/shared/scripts/tracectl" "$COMMAND" "${ARGS[@]}"
