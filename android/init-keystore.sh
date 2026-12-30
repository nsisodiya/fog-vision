#!/usr/bin/env bash
# Generates an RSA-2048 Android release keystore (never committed to git).
# Usage: bash android/init-keystore.sh [output-path]
set -euo pipefail

DIR="$(cd "$(dirname "$0")" && pwd)"
OUT="${1:-$DIR/release.jks}"
ALIAS="${ANDROID_KEY_ALIAS:-fogvision-release}"

if [[ -e "$OUT" ]]; then
  echo "Refusing to overwrite existing keystore: $OUT" >&2
  exit 1
fi

KEYTOOL="${JAVA_HOME:+$JAVA_HOME/bin/}keytool"
command -v "$KEYTOOL" >/dev/null 2>&1 || KEYTOOL="$(command -v keytool)"

if [[ -n "${ANDROID_KEYSTORE_PASSWORD:-}" ]]; then
  STORE_PASS="$ANDROID_KEYSTORE_PASSWORD"
else
  read -r -s -p "Release keystore password (min 6 chars): " STORE_PASS; echo
  read -r -s -p "Confirm password: " STORE_PASS2; echo
  [[ "$STORE_PASS" == "$STORE_PASS2" ]] || { echo "Passwords do not match." >&2; exit 1; }
fi
[[ ${#STORE_PASS} -ge 6 ]] || { echo "Password must be at least 6 characters." >&2; exit 1; }
KEY_PASS="${ANDROID_KEY_PASSWORD:-$STORE_PASS}"

DNAME="${ANDROID_KEY_DNAME:-CN=Fog Vision,O=Private Build,C=IN}"

"$KEYTOOL" -genkeypair -noprompt \
  -keystore "$OUT" \
  -storetype PKCS12 \
  -alias "$ALIAS" \
  -keyalg RSA \
  -keysize 2048 \
  -validity 10000 \
  -storepass "$STORE_PASS" \
  -keypass "$KEY_PASS" \
  -dname "$DNAME"
chmod 600 "$OUT"

echo "Created keystore: $OUT (alias: $ALIAS)"
echo "Back it up securely — losing it prevents updating installed APKs."
echo
echo "For local release builds:"
echo "  BUILD_TYPE=release ANDROID_KEYSTORE_PATH=$OUT ANDROID_KEY_ALIAS=$ALIAS \\"
echo "    ANDROID_KEYSTORE_PASSWORD='...' ANDROID_KEY_PASSWORD='...' bash android/build.sh"
echo
echo "For GitHub Actions secrets (Settings -> Secrets and variables -> Actions):"
echo "  ANDROID_KEYSTORE_BASE64   = $(if [[ "$(uname)" == "Darwin" ]]; then echo "base64 -i '$OUT' | tr -d '\\n'"; else echo "base64 -w0 '$OUT'"; fi)"
echo "  ANDROID_KEYSTORE_PASSWORD = <your keystore password>"
echo "  ANDROID_KEY_ALIAS         = $ALIAS"
echo "  ANDROID_KEY_PASSWORD      = <your key password>"
