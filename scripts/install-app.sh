#!/usr/bin/env bash
# Build Release Trace.app and replace /Applications/Trace.app (local dogfood).
# Replaces exact Trace-owned product paths in place (no Trash). Lifecycle of
# obsolete builds/apps is recorded by Trace skills, not this installer.
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
APP_DIR="$ROOT/app"
DERIVED="$ROOT/build/DerivedData"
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

# Exact owned directory only — never a parent tree or glob.
replace_owned_dir() {
  local path="$1"
  if [[ -e "$path" ]]; then
    if [[ ! -d "$path" ]]; then
      echo "Refusing non-directory replacement: $path" >&2
      exit 1
    fi
    rm -rf "$path"
    echo "Removed previous owned path for replace: $path"
  fi
}

# Caller confirmed this install. Clear stale products so xcodebuild does not leave orphans.
replace_owned_dir "$PRODUCTS"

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

replace_owned_dir "$APP_DST"
cp -R "$APP_SRC" "$APP_DST"
xattr -dr com.apple.quarantine "$APP_DST" 2>/dev/null || true
open -a "$APP_DST"
echo "Installed and launched $APP_DST"
