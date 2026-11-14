#!/usr/bin/env bash
# Build Release Trace.app and replace /Applications/Trace.app (local dogfood).
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
APP_DIR="$ROOT/app"
DERIVED="$ROOT/build/DerivedData"
APP_SRC="$DERIVED/Build/Products/Release/Trace.app"
APP_DST="/Applications/Trace.app"

if ! command -v xcodegen >/dev/null 2>&1; then
  echo "xcodegen required. brew install xcodegen" >&2
  exit 1
fi

if pgrep -x Trace >/dev/null; then
  echo "Quit Trace before replacing its build." >&2
  exit 1
fi

# The caller confirms replacement/cleanup before invoking this installer.
# Keep the prior generated products and installed bundle recoverable in Trash.
trash_existing() {
  swift - "$1" <<'SWIFT'
import Foundation
let fm = FileManager.default
let url = URL(fileURLWithPath: CommandLine.arguments[1])
if fm.fileExists(atPath: url.path) {
    let before = try fm.attributesOfItem(atPath: url.path)
    guard before[.type] as? FileAttributeType == .typeDirectory else {
        fatalError("Refusing a non-directory replacement")
    }
    let current = try fm.attributesOfItem(atPath: url.path)
    guard before[.systemFileNumber] as? NSNumber == current[.systemFileNumber] as? NSNumber,
          before[.modificationDate] as? Date == current[.modificationDate] as? Date else {
        fatalError("Item changed before replacement")
    }
    var destination: NSURL?
    try fm.trashItem(at: url, resultingItemURL: &destination)
    print("Moved previous build to Trash: \(url.path) → \(destination?.path ?? "unknown")")
}
SWIFT
}

trash_existing "$DERIVED/Build/Products"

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

trash_existing "$APP_DST"
cp -R "$APP_SRC" "$APP_DST"
xattr -dr com.apple.quarantine "$APP_DST" 2>/dev/null || true
open -a "$APP_DST"
echo "Installed and launched $APP_DST"
