#!/usr/bin/env bash
# Build Release Trace.app and replace /Applications/Trace.app (local dogfood).
# The caller must have explicit approval to update. Superseded owned bundles
# move to macOS Trash through the fingerprint-checking installer helper.
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
APP_DIR="$ROOT/app"
DERIVED="${TRACE_DERIVED_DATA:-$ROOT/build/DerivedData}"
PRODUCTS="$DERIVED/Build/Products"
APP_SRC="$PRODUCTS/Release/Trace.app"
APP_DST="/Applications/Trace.app"

if ! command -v xcodegen >/dev/null 2>&1; then
  echo "xcodegen required. brew install xcodegen" >&2
  exit 1
fi

if pgrep -x Trace >/dev/null; then
  echo "Quit Trace before replacing its build." >&2
  exit 1
fi

# Exact owned directory only — never a parent tree or glob. The helper checks
# the current fingerprint immediately before moving the item to macOS Trash.
trash_owned_dir() {
  local path="$1"
  if [[ -e "$path" ]]; then
    if [[ ! -d "$path" ]]; then
      echo "Refusing non-directory replacement: $path" >&2
      exit 1
    fi
    python3 "$ROOT/scripts/trash_existing.py" "$path"
  fi
}

# Caller confirmed this install. Move the exact previous product directory to
# Trash so xcodebuild starts without stale products and the prior build remains recoverable.
trash_owned_dir "$PRODUCTS"

cd "$APP_DIR"
xcodegen generate
xcodebuild \
  -project Trace.xcodeproj \
  -scheme Trace \
  -configuration Release \
  -derivedDataPath "$DERIVED" \
  CODE_SIGN_IDENTITY="-" \
  CODE_SIGNING_ALLOWED=YES \
  build

if [[ ! -d "$APP_SRC" ]]; then
  echo "Trace.app not found at $APP_SRC" >&2
  exit 1
fi

# Only Trace's exact managed bundle root is exempted from the broad /Applications
# never-delete prefix. Other apps and contents beneath this path remain protected.
trash_owned_dir "$APP_DST"
cp -R "$APP_SRC" "$APP_DST"
xattr -dr com.apple.quarantine "$APP_DST" 2>/dev/null || true
open -a "$APP_DST"
echo "Installed and launched $APP_DST"
