#!/usr/bin/env bash
set -euo pipefail

# Prerequisites on Ubuntu 22.04:
#   - Node.js 20+, JDK 17 (openjdk-17-jdk), Android SDK Command-line Tools (ANDROID_HOME set)
# Place your PWA files (index.html, manifest.json, sw.js, master_hsk30_2025.json) in ../pwa/

cd "$(dirname "$0")"

echo "=== [1/4] Installing Capacitor dependencies ==="
npm install

if [ ! -d "android" ]; then
  echo "=== [2/4] Initializing Android Gradle project ==="
  npx cap add android
fi

echo "=== [3/4] Syncing offline PWA bundle into Android assets ==="
npx cap sync android

echo "=== [4/4] Building Debug APK (for direct Galaxy Tab sideloading) ==="
cd android
./gradlew assembleDebug
echo "Debug APK ready: android/app/build/outputs/apk/debug/app-debug.apk"

echo ""
echo "--- For Google Play Store (.aab) ---"
echo "1. Generate upload keystore once:"
echo "   keytool -genkey -v -keystore release-key.jks -keyalg RSA -keysize 2048 -validity 10000 -alias hsk30"
echo "2. Configure signingConfigs.release in android/app/build.gradle"
echo "3. Run: ./gradlew bundleRelease"
echo "4. Upload: android/app/build/outputs/bundle/release/app-release.aab to Google Play Console"
