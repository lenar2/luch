#!/bin/bash
# Manual local Xcode verification; no CI trigger, paid runner, signing or upload.
set -euo pipefail
cd "$(dirname "$0")"
if [[ -z "${DEVELOPER_DIR:-}" ]]; then
  current="$(xcode-select -p 2>/dev/null || true)"
  if [[ -x "$current/usr/bin/xcodebuild" ]]; then
    export DEVELOPER_DIR="$current"
  else
    printf '%s\n' 'Set DEVELOPER_DIR to an installed full Xcode, e.g. /Applications/Xcode.app/Contents/Developer.' >&2
    exit 2
  fi
fi
test -x "$DEVELOPER_DIR/usr/bin/xcodebuild"
xcodebuild -version
xcrun --sdk iphonesimulator --show-sdk-version
out="$(mktemp -d "${TMPDIR:-/tmp}/luch-ios-build.XXXXXX")"
echo "Local build output: $out"
xcodebuild -project LUCH.xcodeproj -target LUCH -sdk iphonesimulator -configuration Debug CODE_SIGNING_ALLOWED=NO CONFIGURATION_BUILD_DIR="$out" build
test -x "$out/LUCH.app/LUCH"
/usr/libexec/PlistBuddy -c 'Print CFBundleIdentifier' "$out/LUCH.app/Info.plist"
printf 'LOCAL_BUILD_OK %s\n' "$out/LUCH.app"
