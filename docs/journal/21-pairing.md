# 21 — Pairing: "PODHD Link", Pair from the app, "Connected" next to the dot

Date: 2026-11-21. Request: "let's move ble to bt. I would like to pair my
phone or other device with the podhd bridge" — a good Bluetooth name, pairing
from the app, and a "connected" text next to the green dot.

## 1. Decision: stay on Bluetooth LE, add bonding

Read as "make it a proper paired Bluetooth device", not "switch radio
technology". Pairing exists in LE too (bonding): the bridge then appears under
the phone's paired devices and the link is encrypted. Classic Bluetooth
(a serial-port profile) would mean a new link on both sides and is closed to
iPhone apps; nothing asked for needs it. Not tried.

## 2. What was built

- Name **PODHD Link** (advertisement and adapter alias; the app looks for the
  service UUID, so old and new names both work).
- Bridge (`app/ble_bluez.py`): pairing agent ("Just Works" — the box has no
  screen or keys), RX only writable on an encrypted link, own list of trusted
  devices, INFO characteristic, pairing window. Rules and reasons:
  `docs/protocol/bridge-ble.md`, section Pairing.
- `bridge.sh pair | paired | unpair ADDRESS`.
- App (`BleLink.java`): states `unpaired`, `locked`, `pairing`; `pair()`
  runs Android's own pairing; first write of a connection goes with response
  and "connected" is reported when it got through.
- UI: status pill reads **Connected** next to the green dot (the text used to
  be hidden on a phone); under the header a note with a button — "PODHD Link
  found · this phone is not paired with it yet [Pair]", "… not open for
  pairing … [Try again]", "Bluetooth is off [Turn on]"; Setup → Bluetooth →
  "Pair another device".

## 3. Things found on the way

- **A paired phone is not announced by StartNotify.** bluetoothd 5.48 keeps a
  paired device's subscription and calls StartNotify once, not per
  connection (read in its source, not waited for on the device). The bridge
  now treats a phone's first write of a connection as "it is here".
- **Bond-state broadcast did not arrive** in the app when the receiver was
  registered `RECEIVER_NOT_EXPORTED`: the pairing completed (bridge: "paired
  with Pixel 6", link encrypted) and the app sat at "Pairing…". Now
  registered exported (the action is protected) and the bond state is also
  polled every 0.5 s.
- **An unpaired device can occupy the only connection.** The Mac
  (`tools/bletest.py`, first time this tool got a connection) stayed linked
  for 35 s and the phone could not get in. Now an unpaired device is dropped
  after 20 s (90 s while pairing is open). The limit itself has not been
  watched firing.
- Android caches the services of a paired device; the app calls the hidden
  `BluetoothGatt.refresh()` before discovery (log shows the call; whether it
  is needed was not tested).
- Android's pairing question offers "Also allow access to contacts and call
  history" (unticked by default, left unticked). The bridge has no use for
  it; not found how to suppress the line.

## 4. Checks (Pixel 6, Android 16, app 0.1.36 working tree; Jetson bridge)

| Check | Result |
|---|---|
| Bluetooth off on the phone | note "Bluetooth is off" + Turn on → Android's question → Allow → app searches |
| Unpaired phone, pairing open (no device paired yet) | "PODHD Link found …" + Pair → "Pair with PODHD Link?" → paired; bridge: "paired with Pixel 6", "pairing closed" |
| Paired phone | connects by itself, "Connected", 512-byte packets, link shown as encrypted (`hcitool con`: AUTH ENCRYPT) |
| Control | amp POWER tapped twice in the app → POD amp off, on (readback) |
| `systemctl restart bluetooth` + bridge restart | phone back in ~10 s; device now listed under its identity address (it pairs from a private one) |
| Unpaired device (Mac) | connects, subscribes, "no preset names within 8 s"; its toggle command changed nothing |
| Phone forgets the bridge; bridge still has a paired device | "not open for pairing" + Try again |
| Jetson switched on again → Try again → Pair | "pairing open - just switched on"; connected 10 s after start, "is on" 28 s later; closed after 3 min |
| `bridge.sh pair` | "pairing open - bridge.sh pair" within 5 s |
| Setup → Pair another device | toast "PODHD Link takes a new device for the next 3 minutes"; bridge: "opened from a paired device" |
| Self-tests | UI 78 / 79 / 16 (new: pairing states, Setup button), `ble.py --selftest` ok |

The last pairing (row 8) was not driven by me: the Jetson restarted at 10:54
UTC and someone answered the phone's questions; I found it connected. It did
exercise the fixed "pairing finished" path.

## 5. The Jetson restarted twice without a shutdown record

About 10:37 and 10:54 UTC (`last -x`: boots with no shutdown entry; the
journal is not persistent, so nothing from before survives). Not ordered by
me. The second came seconds after the app showed "Switch the bridge off and
on…", and the phone was then operated by hand — a power cycle by the user
fits; a crash cannot be ruled out from here. While the Jetson was coming up,
SSH over Wi-Fi was gone for about 4 minutes (the only way in now).

## 6. Open

- A second phone / tablet, an iPhone (no app yet), the Mac bridge with
  pairing.
- Phone still paired but the bridge has forgotten it (`bridge.sh unpair`):
  not tried; expected to need "Forget" on the phone.
- No code comparison: someone in range during an open window can pair.
  Closing that needs a screen or a button on the box.
- Default login of the Jetson.

## 7. Version in Setup (same day)

Request: "Add app version in the setup menu (maybe as the first item)."

- Setup now starts with a **Version** card. Phone app: "App 0.1.N" (from the
  installed package, `PodBridge.version()`) and "Bridge 0.1.N" (what the
  connected bridge reports in its state, `bridge_version`; "not connected"
  otherwise). Browser: "App 0.1.N" = the bridge's version, since the browser
  UI is served by it.
- Both numbers are 0.1.<commit count>: the app's at `android/build.sh` time,
  the bridge's at `deploy.sh` time (file `VERSION` on the box; from git when
  run in the repository). Equal numbers = same commit.
- Self-tests: 79 / 80 / 16.
