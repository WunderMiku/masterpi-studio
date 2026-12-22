#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
ANDROID_DIR="$ROOT_DIR/android"
MOBILE_WEB_DIR="$ROOT_DIR/mobile-app"
BUILD_DIR="$ANDROID_DIR/build"
SDK="${ANDROID_HOME:-/opt/android-sdk}"
BUILD_TOOLS="$SDK/build-tools/35.0.0"
PLATFORM_JAR="$SDK/platforms/android-35/android.jar"
KEYSTORE="$ANDROID_DIR/masterpi-release.keystore"
OUT_APK="$ROOT_DIR/MasterPiStudio-1.0.0.apk"

echo "[1/6] Building portrait mobile-app bundle..."
npm --prefix "$MOBILE_WEB_DIR" run build

echo "[2/6] Staging web assets into android/assets/www..."
rm -rf "$BUILD_DIR" "$ANDROID_DIR/assets/www"
mkdir -p "$BUILD_DIR/res_flat" "$BUILD_DIR/gen" "$BUILD_DIR/classes" "$BUILD_DIR/dex" "$ANDROID_DIR/assets/www"
cp -r "$MOBILE_WEB_DIR/dist/." "$ANDROID_DIR/assets/www/"

echo "[3/6] Compiling Android resources with aapt2..."
"$BUILD_TOOLS/aapt2" compile --dir "$ANDROID_DIR/res" -o "$BUILD_DIR/res_flat/resources.zip"
"$BUILD_TOOLS/aapt2" link \
  -I "$PLATFORM_JAR" \
  --manifest "$ANDROID_DIR/AndroidManifest.xml" \
  -A "$ANDROID_DIR/assets" \
  --java "$BUILD_DIR/gen" \
  --min-sdk-version 24 \
  --target-sdk-version 35 \
  -o "$BUILD_DIR/unaligned.apk" \
  "$BUILD_DIR/res_flat/resources.zip"

echo "[4/6] Compiling Java sources & converting to DEX with d8..."
find "$ANDROID_DIR/java" "$BUILD_DIR/gen" -name "*.java" > "$BUILD_DIR/sources.txt"
javac --release 11 -cp "$PLATFORM_JAR" -d "$BUILD_DIR/classes" @"$BUILD_DIR/sources.txt"
"$BUILD_TOOLS/d8" --min-api 24 --lib "$PLATFORM_JAR" --output "$BUILD_DIR/dex" $(find "$BUILD_DIR/classes" -name "*.class")

echo "[5/6] Packaging classes.dex & running zipalign..."
cp "$BUILD_DIR/dex/classes.dex" "$BUILD_DIR/classes.dex"
(cd "$BUILD_DIR" && zip -q -u "$BUILD_DIR/unaligned.apk" classes.dex)
"$BUILD_TOOLS/zipalign" -f -p 4 "$BUILD_DIR/unaligned.apk" "$BUILD_DIR/aligned.apk"

echo "[6/6] Signing & verifying MasterPiStudio-1.0.0.apk..."
if [ ! -f "$KEYSTORE" ]; then
  keytool -genkeypair -v \
    -keystore "$KEYSTORE" \
    -storepass masterpi2026 \
    -keypass masterpi2026 \
    -alias masterpi \
    -keyalg RSA \
    -keysize 2048 \
    -validity 10000 \
    -dname "CN=MasterPi Studio, OU=Robotics, O=MasterPi, L=Local, ST=Local, C=CN" >/dev/null 2>&1
fi

"$BUILD_TOOLS/apksigner" sign \
  --ks "$KEYSTORE" \
  --ks-key-alias masterpi \
  --ks-pass pass:masterpi2026 \
  --key-pass pass:masterpi2026 \
  --v1-signing-enabled true \
  --v2-signing-enabled true \
  --v3-signing-enabled true \
  --out "$OUT_APK" \
  "$BUILD_DIR/aligned.apk"

"$BUILD_TOOLS/apksigner" verify --verbose "$OUT_APK" | head -n 12
ls -lh "$OUT_APK"
echo "SUCCESS: Built installable Android APK -> $OUT_APK"
