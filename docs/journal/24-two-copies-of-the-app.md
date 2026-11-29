# 24 — "Connected" in the phone's settings, "Searching…" in the app

Date: 2026-11-21. The user took photos, came back to the app: no connection,
while Android's Bluetooth settings showed PODHD Link as connected.

## What was found (phone still in that state)

- Bridge: phone connected, encrypted, session on since my last deploy; no
  disconnect logged.
- Phone, `dumpsys bluetooth_manager`: the app itself still had a registered
  GATT client with a connection to the bridge.
- Phone, `dumpsys activity`: **two** `MainActivity` records in the app's task.
  #0 started by my `adb shell am start -n …` (an intent without
  MAIN/LAUNCHER), #1 by the launcher icon. Android treats the two intents as
  different and puts a new copy on top instead of bringing the old one back.
- Each copy has its own `BleLink`. The old copy kept the connection; the new
  one scanned for a bridge that does not advertise while it is connected
  (one connection, journal 18) → "Searching…" for ever.

So the trigger was the way I had been starting the app during testing, plus a
launch from the icon. Before pairing the same thing would have happened; it
just had not been done in that order.

## Fix (app)

- `android:launchMode="singleTask"`: one copy of the screen, however it is
  started.
- `BleLink.scan()` first asks Android whether the paired bridge is already
  linked (`getConnectedDevices(GATT)`) and attaches to it directly instead of
  scanning. Meant for a link that outlives the app; that case was not
  produced, so this part is untested.

## Check

App 0.2.15 on the Pixel 6: started by `adb am start -n …` → 1 copy; home;
started with the launcher's intent (MAIN / LAUNCHER) → "brought to the
front", still 1 copy, status "Connected". The same sequence gave 2 copies
before. Not repeated with the camera in between.

For my own testing: start the app with
`adb shell am start -a android.intent.action.MAIN -c android.intent.category.LAUNCHER -n org.podhd500.remote/.MainActivity`.
