# 12 — Bluetooth bridge, phase 1 (2026-11-18)

Goal: phone app ⇄ Bluetooth ⇄ this laptop ⇄ USB ⇄ POD, both directions, with
the laptop translating. The translation layer already exists (`device.Hub`,
journal 11); this step adds the Bluetooth link and makes the UI able to use it.

## Choosing the Bluetooth flavour

| Option | Outcome |
|---|---|
| Bluetooth networking (PAN) and plain HTTP over it | Not available: macOS no longer offers Bluetooth PAN. |
| Bluetooth Classic serial (RFCOMM/SPP) | Works Mac ↔ Android, but iOS cannot use it without Apple's accessory programme, and small bridge boards mostly do BLE. Not chosen. |
| **Bluetooth LE, laptop as GATT peripheral** | Chosen. Works with Android and iOS, and the same link can later be served by a small board instead of the laptop. |

## Mac side

- `pip install pyobjc-framework-CoreBluetooth` failed: current pyobjc has no
  build for Python 3.8 and the source build needs newer tools. Pinned 9.2
  (`--only-binary :all:`) installs. `requirements.txt` now records the venv.
- `app/ble.py`: CoreBluetooth peripheral with one service (RX write, TX
  notify), message framing, and `BleBridge` gluing it to the Hub.
  `app/server.py --ble` starts it next to the HTTP server.
- First advertise attempt worked without a permission problem (iTerm declares
  Bluetooth use).
- Link format and command list: `docs/protocol/bridge-ble.md`.

### Caught by the self-test

The reply id was first called `id` — which is also the parameter id field of
`param` commands, so the bridge stripped the parameter id. Renamed to `rid`.

## UI side

`app/static/app.js` now has two transports behind the same `cmd()` / state
path: HTTP (browser) and native (`window.PodBridge`, provided by the phone
shell). `selftest.html?native` runs the click-through test on the native
transport with a stand-in for the phone shell: 50/50 on both.

## State at this point

Server running as `app/server.py --ble`: USB to the POD and advertising over
Bluetooth. No phone has connected yet — the Android app is the next step.

## Android app

No Android toolchain on this Mac (JDK 11 and 17 only). With the user's OK the
Android SDK command-line tools were downloaded (`~/Library/Android/sdk`,
500 MB: platform 34, build-tools 34.0.0, platform-tools) and the license accepted.

`android/` is a plain-Java app with no dependencies, built without Gradle
(`android/build.sh`: aapt2 → javac → d8 → zipalign → apksigner; 42 KB APK):

- `MainActivity` — a WebView showing the same files as `app/static` (copied
  into the APK at build time) and exposing `window.PodBridge`.
- `BleLink` — BLE central: scan for the service, connect, MTU 517, subscribe,
  one write in flight at a time, automatic reconnect.
- `Framing` — Java mirror of the framing in `app/ble.py`.

It compiled and built on the first attempt.

## First run on a phone (Pixel 6, Android 16, installed with adb)

Bridge: `app/server.py --ble`, POD on USB. Bluetooth permissions were granted
with `adb shell pm grant` instead of the on-screen prompt.

- App start → scan → connect → MTU 517 → subscribed: bridge log "phone
  connected, 512 bytes per packet". The app showed the POD's current preset
  (04B Little Man, with the user's unsaved edits) a few seconds after launch.
- Phone → POD: tapping the wah's on/off switch (via `adb shell input tap`)
  switched the block on, and off again on the second tap — each confirmed by
  re-reading the edit buffer from the POD. Dragging the MIX slider from 100 %
  to the middle read back as 50 %.
- POD side → phone: bypassing Tube Comp through the bridge's HTTP API showed
  on the phone (block dimmed in the signal path).
- While checking, MIX kept changing between reads without anything sent from
  here (75 %, then 22 %): the phone was being used by hand at that moment.

Not measured: latency, range, behaviour when the link drops mid-drag, a real
footswitch press travelling POD → phone (the code path is the same as the
HTTP-originated change and passes in the loopback test, but nobody pressed a
footswitch during this run). No pairing/encryption yet.

## User's own test (same evening)

The user tried the app by hand: control from the phone works, and turning
knobs and pressing footswitches on the POD shows up in the app. That closes
the "physical footswitch → phone" item above as a hands-on check (no log or
measurement taken). Pairing/encryption deferred to phase 2 on the user's call.

Bridge stopped at the end of the session (the POD was being powered down).
Still open: latency/range numbers, link loss mid-gesture, saving to a stored
preset (untested, needs the user's go-ahead), the items in `docs/ui/README.md`.
