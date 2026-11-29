# Android app

A thin shell: the UI is the web UI from `ui` (copied into the APK when
building), shown in a WebView; `BleLink` carries its commands to the bridge
over Bluetooth LE (`docs/link-protocol.md`).

    android/build.sh                                            # -> android/build/podhd500.apk
    ~/Library/Android/sdk/platform-tools/adb install -r android/build/podhd500.apk

Needs the Android SDK (platform 34, build-tools 34.0.0) and a JDK 11+; no
Gradle. The debug signing key is created on first build in `android/keystore/`
(not committed); keep it, or the phone will refuse updates over an older build.

The app needs a bridge in reach: on a laptop `.venv/bin/python bridge/server.py --ble`
(nothing to pair), or the bridge on a Linux board (`bridge/boards/`), which shows up as
"PODHD Link" and is paired from inside the app. Without a bridge the app opens and
shows the last preset it received.
