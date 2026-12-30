#!/usr/bin/env bash
# Installs the built Fog Vision APK onto a connected Android device via adb.
# Usage: bash android/install.sh [path/to.apk]
set -euo pipefail

DIR="$(cd "$(dirname "$0")" && pwd)"
APK="${1:-$DIR/build/fog-vision.apk}"

[[ -f "$APK" ]] || { echo "APK not found: $APK (run bash android/build.sh first)" >&2; exit 1; }
command -v adb >/dev/null 2>&1 || { echo "adb not found in PATH." >&2; exit 1; }

DEVICES="$(adb devices | awk 'NR>1 && $2=="device" {print $1}')"
[[ -n "$DEVICES" ]] || { echo "No authorized Android device found. Enable USB debugging and reconnect." >&2; exit 1; }

adb install -r "$APK"
echo "Installed $APK."
echo "Debug WebView/camera logs with: adb logcat -s chromium:* AndroidRuntime:*"
