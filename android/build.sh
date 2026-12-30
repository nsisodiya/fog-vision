#!/usr/bin/env bash
# Zero-dependency builder for Fog Vision Android APKs (debug or signed release).
# Uses only JDK 17 + Android SDK 35 command-line tools (no Gradle, no network).
#
# Examples:
#   bash android/build.sh                          # local debug APK
#   BUILD_TYPE=release \
#     ANDROID_KEYSTORE_PATH=android/release.jks \
#     ANDROID_KEYSTORE_PASSWORD=... \
#     ANDROID_KEY_ALIAS=fogvision-release \
#     ANDROID_KEY_PASSWORD=... \
#     bash android/build.sh                        # signed release APK + .sha256
set -euo pipefail

DIR="$(cd "$(dirname "$0")" && pwd)"
REPO="$(cd "$DIR/.." && pwd)"
BUILD_TYPE="${BUILD_TYPE:-debug}"
[[ "$BUILD_TYPE" == "debug" || "$BUILD_TYPE" == "release" ]] || {
  echo "Invalid BUILD_TYPE='$BUILD_TYPE' (expected debug or release)" >&2; exit 1;
}

# Locate Android SDK across macOS Homebrew, macOS user SDK, and Linux CI.
if [[ -z "${ANDROID_SDK_ROOT:-}" ]]; then
  for cand in \
    "${ANDROID_HOME:-}" \
    "/opt/homebrew/share/android-commandlinetools" \
    "$HOME/Library/Android/sdk" \
    "$HOME/Android/Sdk"; do
    if [[ -n "$cand" && -d "$cand/build-tools/35.0.0" ]]; then
      ANDROID_SDK_ROOT="$cand"; break
    fi
  done
fi
[[ -n "${ANDROID_SDK_ROOT:-}" ]] || { echo "Android SDK 35 not found; set ANDROID_SDK_ROOT." >&2; exit 1; }

BUILD_TOOLS="${ANDROID_BUILD_TOOLS:-$ANDROID_SDK_ROOT/build-tools/35.0.0}"
ANDROID_JAR="${ANDROID_JAR:-$ANDROID_SDK_ROOT/platforms/android-35/android.jar}"

# Locate JDK tools across JAVA_HOME, macOS JBR, and PATH.
if [[ -z "${JAVA_HOME:-}" ]]; then
  if [[ -d "/Users/sethi/Library/Java/JavaVirtualMachines/jbr-17.0.14/Contents/Home" ]]; then
    JAVA_HOME="/Users/sethi/Library/Java/JavaVirtualMachines/jbr-17.0.14/Contents/Home"
  elif command -v javac >/dev/null 2>&1; then
    JAVA_HOME="$(dirname "$(dirname "$(command -v javac)")")"
  fi
fi

AAPT2="$BUILD_TOOLS/aapt2"
D8="$BUILD_TOOLS/d8"
ZIPALIGN="$BUILD_TOOLS/zipalign"
APKSIGNER="$BUILD_TOOLS/apksigner"
JAVAC="${JAVA_HOME:+$JAVA_HOME/bin/}javac"
KEYTOOL="${JAVA_HOME:+$JAVA_HOME/bin/}keytool"

for tool in "$AAPT2" "$D8" "$ZIPALIGN" "$APKSIGNER" "$JAVAC" "$KEYTOOL" zip; do
  command -v "$tool" >/dev/null 2>&1 || [[ -x "$tool" ]] || { echo "Missing tool: $tool" >&2; exit 1; }
done
[[ -f "$ANDROID_JAR" ]] || { echo "Missing android.jar: $ANDROID_JAR" >&2; exit 1; }

# Read defaults from AndroidManifest.xml so CI can override without editing tracked files.
MANIFEST_VC="$(grep -oE 'android:versionCode="[0-9]+"' "$DIR/AndroidManifest.xml" | grep -oE '[0-9]+' | head -n1)"
MANIFEST_VN="$(grep -oE 'android:versionName="[^"]+"' "$DIR/AndroidManifest.xml" | sed -E 's/.*="([^"]+)"/\1/' | head -n1)"
VERSION_CODE="${VERSION_CODE:-$MANIFEST_VC}"
VERSION_NAME="${VERSION_NAME:-$MANIFEST_VN}"
[[ "$VERSION_CODE" =~ ^[0-9]+$ ]] || { echo "Invalid VERSION_CODE='$VERSION_CODE'" >&2; exit 1; }
[[ -n "$VERSION_NAME" ]] || { echo "Invalid VERSION_NAME" >&2; exit 1; }

# Fail fast on release builds without explicit signing credentials.
if [[ "$BUILD_TYPE" == "release" ]]; then
  : "${ANDROID_KEYSTORE_PATH:?Set ANDROID_KEYSTORE_PATH for BUILD_TYPE=release}"
  : "${ANDROID_KEYSTORE_PASSWORD:?Set ANDROID_KEYSTORE_PASSWORD for BUILD_TYPE=release}"
  : "${ANDROID_KEY_ALIAS:?Set ANDROID_KEY_ALIAS for BUILD_TYPE=release}"
  : "${ANDROID_KEY_PASSWORD:?Set ANDROID_KEY_PASSWORD for BUILD_TYPE=release}"
  [[ -f "$ANDROID_KEYSTORE_PATH" ]] || { echo "Keystore not found: $ANDROID_KEYSTORE_PATH" >&2; exit 1; }
fi

BUILD="$DIR/build"
ASSETS="$BUILD/assets"
RES_ZIP="$BUILD/res.zip"
GEN="$BUILD/gen"
CLASSES="$BUILD/classes"
DEX="$BUILD/dex"
UNSIGNED="$BUILD/unsigned.apk"
ALIGNED="$BUILD/aligned.apk"
OUT_APK="$BUILD/fog-vision.apk"
VERSIONED_APK="$BUILD/fog-vision-v${VERSION_NAME}-${BUILD_TYPE}.apk"

rm -rf "$BUILD"
mkdir -p "$ASSETS" "$GEN" "$CLASSES" "$DEX"

# 1. Stage current web app assets and manifest (so CI version overrides never edit tracked files).
cp "$REPO/index.html" "$REPO/favicon.ico" "$REPO/apple-touch-icon.png" "$REPO/LICENSE" "$ASSETS/"
STAGED_MANIFEST="$BUILD/AndroidManifest.xml"
sed -E \
  -e "s/android:versionCode=\"[0-9]+\"/android:versionCode=\"$VERSION_CODE\"/" \
  -e "s/android:versionName=\"[^\"]+\"/android:versionName=\"$VERSION_NAME\"/" \
  "$DIR/AndroidManifest.xml" > "$STAGED_MANIFEST"

# 2. Compile & link Android resources.
"$AAPT2" compile --dir "$DIR/res" -o "$RES_ZIP"
"$AAPT2" link \
  -o "$UNSIGNED" \
  -I "$ANDROID_JAR" \
  --manifest "$STAGED_MANIFEST" \
  --min-sdk-version 24 \
  --target-sdk-version 35 \
  --auto-add-overlay \
  --java "$GEN" \
  -A "$ASSETS" \
  "$RES_ZIP"

# 3. Compile Java sources (strict lint checks, Java 11 bytecode for D8).
JAVA_FILES=()
while IFS= read -r f; do JAVA_FILES+=("$f"); done < <(find "$DIR/src" "$GEN" -name '*.java' | sort)
"$JAVAC" --release 11 -Xlint:all,-options -Werror -cp "$ANDROID_JAR" -d "$CLASSES" "${JAVA_FILES[@]}"

# 4. Dex bytecode.
CLASS_FILES=()
while IFS= read -r f; do CLASS_FILES+=("$f"); done < <(find "$CLASSES" -name '*.class' | sort)
"$D8" --min-api 24 --lib "$ANDROID_JAR" --output "$DEX" "${CLASS_FILES[@]}"

# 5. Add classes.dex to APK and zipalign.
(cd "$DEX" && zip -q -u "$UNSIGNED" classes.dex)
"$ZIPALIGN" -f -p 4 "$UNSIGNED" "$ALIGNED"

# 6. Sign APK via environment variables (no secrets ever printed or committed).
if [[ "$BUILD_TYPE" == "release" ]]; then
  "$APKSIGNER" sign \
    --ks "$ANDROID_KEYSTORE_PATH" \
    --ks-pass "env:ANDROID_KEYSTORE_PASSWORD" \
    --ks-key-alias "$ANDROID_KEY_ALIAS" \
    --key-pass "env:ANDROID_KEY_PASSWORD" \
    --v1-signing-enabled true \
    --v2-signing-enabled true \
    --v3-signing-enabled true \
    --v4-signing-enabled false \
    --out "$VERSIONED_APK" \
    "$ALIGNED"
else
  KEYSTORE="${ANDROID_KEYSTORE_PATH:-$HOME/.android/debug.keystore}"
  if [[ ! -f "$KEYSTORE" ]]; then
    KEYSTORE="$BUILD/debug.keystore"
    "$KEYTOOL" -genkeypair -noprompt -keystore "$KEYSTORE" \
      -storepass android -alias androiddebugkey -keypass android \
      -keyalg RSA -keysize 2048 -validity 10000 \
      -dname "CN=Fog Vision Local Debug,O=Local,C=IN" >/dev/null
  fi
  "$APKSIGNER" sign \
    --ks "$KEYSTORE" \
    --ks-pass pass:android \
    --ks-key-alias "${ANDROID_KEY_ALIAS:-androiddebugkey}" \
    --key-pass pass:android \
    --out "$VERSIONED_APK" \
    "$ALIGNED"
fi

cp "$VERSIONED_APK" "$OUT_APK"

# 7. Write SHA-256 checksum.
if command -v sha256sum >/dev/null 2>&1; then
  (cd "$BUILD" && sha256sum "$(basename "$VERSIONED_APK")" > "$(basename "$VERSIONED_APK").sha256")
else
  (cd "$BUILD" && shasum -a 256 "$(basename "$VERSIONED_APK")" > "$(basename "$VERSIONED_APK").sha256")
fi

# 8. Verify signature and enforce zero-INTERNET-permission invariant.
"$APKSIGNER" verify --verbose --print-certs "$VERSIONED_APK" | head -n 12
BADGING="$("$AAPT2" dump badging "$VERSIONED_APK")"
if echo "$BADGING" | grep -q "android.permission.INTERNET"; then
  echo "ERROR: APK unexpectedly requests INTERNET permission!" >&2
  exit 1
fi
echo "$BADGING" | grep -E "^(package:|sdkVersion:|targetSdkVersion:|application-label:|uses-permission:|uses-feature:)"
cat "$VERSIONED_APK.sha256"
ls -lh "$VERSIONED_APK" "$OUT_APK"
