#!/bin/sh
# Build the Android app without Gradle:  android/build.sh  ->  android/build/podhd500.apk
# Needs: a JDK (11+), and the Android SDK with "platforms;android-34" and "build-tools;34.0.0".
#   ANDROID_SDK_ROOT  default: $HOME/Library/Android/sdk
# The web UI is copied from ui/, so the phone runs the same UI as the browser.
set -e
cd "$(dirname "$0")"
SDK=${ANDROID_SDK_ROOT:-$HOME/Library/Android/sdk}
BT=$SDK/build-tools/34.0.0
PLATFORM=$SDK/platforms/android-34/android.jar
[ -f "$PLATFORM" ] && [ -x "$BT/aapt2" ] || { echo "Android SDK not found under $SDK (need platforms;android-34 and build-tools;34.0.0)"; exit 1; }
if [ -z "$JAVA_HOME" ]; then
  for j in /usr/local/opt/openjdk@17 /Library/Java/JavaVirtualMachines/adoptopenjdk-11.jdk/Contents/Home; do
    [ -x "$j/bin/javac" ] && { JAVA_HOME=$j; break; }
  done
fi
export JAVA_HOME PATH="$JAVA_HOME/bin:$PATH"
# Only has to grow with every build that gets installed. 1000: builds from before the repository was published
# counted from 1, and Android refuses to install a lower number over a higher one.
VERSION_CODE=$((1000 + $(git rev-list --count HEAD 2>/dev/null || echo 1)))
VERSION_NAME=$(../tools/version.sh app)                               # the app's own version: moves when android/ or the UI changes

rm -rf build && mkdir -p build/classes build/dex build/gen build/assets/www
cp ../ui/index.html ../ui/gear.js ../ui/transport.js ../ui/app.js ../ui/style.css ../ui/catalog.json ../ui/sample.json build/assets/www/
# photos of the original gear (optional; made by tools/gearimg/build.py)
[ -f ../ui/gearimg.json ] && cp ../ui/gearimg.json build/assets/www/ && cp -R ../ui/gear build/assets/www/gear

"$BT/aapt2" compile --dir res -o build/res.zip
"$BT/aapt2" link -o build/unsigned.apk -I "$PLATFORM" --manifest AndroidManifest.xml -A build/assets --java build/gen \
  --min-sdk-version 26 --target-sdk-version 34 --version-code "$VERSION_CODE" --version-name "$VERSION_NAME" build/res.zip
javac -nowarn -source 8 -target 8 -classpath "$PLATFORM" -d build/classes $(find src build/gen -name '*.java') 2>&1 | grep -v "bootstrap class path\|^1 warning\|source value 8\|target value 8\|To suppress warnings" || true
[ -f build/classes/org/podhd500/remote/MainActivity.class ] || { echo "javac failed"; exit 1; }
"$BT/d8" --release --lib "$PLATFORM" --min-api 26 --output build/dex $(find build/classes -name '*.class')
(cd build/dex && zip -q -j ../unsigned.apk classes.dex)
"$BT/zipalign" -f 4 build/unsigned.apk build/aligned.apk

# Debug signing key, kept outside build/ so updates keep installing over older builds. Not committed.
KS=keystore/debug.keystore
if [ ! -f "$KS" ]; then
  mkdir -p keystore
  keytool -genkeypair -keystore "$KS" -storepass android -keypass android -alias podhd500 -keyalg RSA -keysize 2048 \
    -validity 10000 -dname "CN=POD HD500 debug" >/dev/null 2>&1
fi
"$BT/apksigner" sign --ks "$KS" --ks-pass pass:android --key-pass pass:android --out build/podhd500.apk build/aligned.apk
"$BT/apksigner" verify build/podhd500.apk
ls -l build/podhd500.apk
echo "version $VERSION_NAME"
