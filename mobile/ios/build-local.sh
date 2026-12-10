#!/bin/bash
# Manual local Xcode verification; no hosted CI, signing or upload.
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
builder="$DEVELOPER_DIR/usr/bin/xcodebuild"
sdk="$DEVELOPER_DIR/Platforms/iPhoneSimulator.platform/Developer/SDKs/iPhoneSimulator.sdk"
test -x "$builder"
test -d "$sdk"
arch="$(/usr/bin/uname -m)"
case "$arch" in arm64|x86_64) ;; *) echo "Unsupported local simulator architecture: $arch" >&2; exit 2;; esac
out="${LUCH_BUILD_DIR:-}"
if [[ -z "$out" ]]; then out="$(mktemp -d "${TMPDIR:-/tmp}/luch-ios-build.XXXXXX")"; fi
mkdir -p "$out"
out="$(cd "$out" && pwd -P)"
echo "Local Xcode build: $out ($arch)"
"$builder" -version
"$builder" -project LUCH.xcodeproj -target LUCH -sdk "$sdk" -configuration Debug CODE_SIGNING_ALLOWED=NO CONFIGURATION_BUILD_DIR="$out" ARCHS="$arch" ONLY_ACTIVE_ARCH=YES build
test -x "$out/LUCH.app/LUCH"
/usr/bin/file "$out/LUCH.app/LUCH"
printf 'LOCAL_BUILD_OK %s\n' "$out/LUCH.app"
