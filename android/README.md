# Fog Vision — Android APK (Build & Release Provisioning)

Zero-dependency native Android wrapper for **Fog Vision**. Built purely with JDK 17 and Android SDK 35 command-line tools (`aapt2`, `javac`, `d8`, `zipalign`, `apksigner`) — no Gradle and no network downloads.

> **Licence note ([`../LICENSE`](../LICENSE) §1(b) & §2(a)):** Building and running privately on your own devices is allowed. Distributing APKs publicly, publishing to app stores, or hosting for others requires Narendra Sisodiya's written permission. The CI workflow therefore builds private artifacts by default and only drafts a GitHub Release when repository variable `ENABLE_ANDROID_RELEASE` is explicitly set to `true`.

## Privacy & Security Guarantees

- **No `INTERNET` permission** in `AndroidManifest.xml` (enforced by `build.sh` on every build) — camera video cannot leave the device at OS level.
- Bundled assets (`index.html`, `favicon.ico`, `apple-touch-icon.png`, `LICENSE`) are served from `https://fogvision.local/` via `shouldInterceptRequest`.
- Only `RESOURCE_VIDEO_CAPTURE` from `https://fogvision.local` is granted (no microphone).
- External links open in the system browser via `Intent.ACTION_VIEW`.

## Local Debug Build & Install

```bash
bash android/build.sh
bash android/install.sh
```

Outputs `android/build/fog-vision-v<version>-debug.apk`, its `.sha256` checksum, and a convenience copy at `android/build/fog-vision.apk`.

## Signed Release Build (Local)

1. Generate a release keystore once (gitignored by `android/.gitignore`):
   ```bash
   bash android/init-keystore.sh
   ```
   Back up `android/release.jks` securely — losing it prevents updating installed APKs.

2. Build a signed release APK (v2 + v3 signatures, zero secrets printed):
   ```bash
   BUILD_TYPE=release \
   VERSION_NAME=1.1.0 \
   VERSION_CODE=2 \
   ANDROID_KEYSTORE_PATH=android/release.jks \
   ANDROID_KEY_ALIAS=fogvision-release \
   ANDROID_KEYSTORE_PASSWORD='...' \
   ANDROID_KEY_PASSWORD='...' \
   bash android/build.sh
   ```

## GitHub Actions CI ([`.github/workflows/android-apk.yml`](../.github/workflows/android-apk.yml))

1. Add these repository secrets (**Settings → Secrets and variables → Actions**):
   - `ANDROID_KEYSTORE_BASE64` — `base64 -i android/release.jks | tr -d '\n'` (macOS) or `base64 -w0 android/release.jks` (Linux)
   - `ANDROID_KEYSTORE_PASSWORD`
   - `ANDROID_KEY_ALIAS`
   - `ANDROID_KEY_PASSWORD`
2. Trigger manually via **Actions → Android APK → Run workflow** (`debug` or `release`), which uploads the APK and `.sha256` as a 30-day artifact.
3. Only after written author approval to publish, set repository variable `ENABLE_ANDROID_RELEASE=true` and push a tag `android-v<version>` to create a **draft** GitHub Release with the signed APK and checksum.

## Notes

- Target SDK 35 (`minSdkVersion 24`). Edge-to-edge black bars and `shortEdges` cutout mode let the camera view fill the display; CSS `env(safe-area-inset-*)` pads controls away from cutouts.
- Back button closes fullscreen video, `#info`, `#tune`, or camera-permission help overlays before exiting.
- The `FogVision.in` watermark and Narendra Sisodiya copyright remain intact as required by `LICENSE`.
