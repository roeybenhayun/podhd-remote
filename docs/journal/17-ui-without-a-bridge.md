# 17 — The phone app shows the UI without a bridge

Date: 2026-11-20. Request: "I would like to show the ui also if bluetooth is
not connected. At the moment, the Android app is empty since it's not able to
connect to the box (which is turned off)."

## 1. Why it was empty

The page draws nothing until the bridge has sent a state (`render()` returns
while `S` is null). In the phone app the state only arrives over Bluetooth, so
with no bridge in reach there was a header, a "Searching…" pill and an empty
page. (After a connection had been lost the last state already stayed on
screen; only a start without a bridge was empty.)

## 2. What it does now

- The app keeps the last state the bridge sent (preset, chain, values, preset
  names) on the phone: `localStorage`, key `podhd.snapshot.1`, written at most
  every 1.5 s. At start it shows that state at once and replaces it when the
  bridge answers.
- Very first start (nothing kept yet): `app/static/sample.json`, a state made
  from the simulator (set list 1, 04B "Little Man") with `tools/mksample.py`.
- A note under the header says what is on screen: "Not connected · showing the
  last preset received" or "… a sample preset". The status pill keeps saying
  Searching… / Connecting… / Bluetooth is off.
- Looking works (chain, stage, pickers, tabs, preset list). Changing does not:
  every command is refused with the existing toast "Not connected to the
  bridge". Knob drags move the knob on screen and are dropped; the next state
  from the bridge puts everything right.
- Considered and not done: a full offline simulator in the app (browse and
  edit all 512 presets without the POD). It would need the preset files and
  the decoder (`tools/patch.py`, Python) inside the app.

## 3. Changes

- `app/static/transport.js`: `live` flag, `gotState()`, `showSnapshot()`; the
  pill is green only for a live state. `index.html` / `style.css`: the note.
  `app.js`: `showSnapshot()` at start, native transport only — a browser gets
  the page from the bridge itself, so there is always a state.
- `android/.../MainActivity.java`: `setDomStorageEnabled(true)`; without it a
  WebView has no `localStorage`. `android/build.sh` packs `sample.json`.
- `app/static/selftest.html?offline` + `tools/apptest.sh`: third scenario, the
  phone shell's stand-in stays unconnected until told.

## 4. Checks

- `tools/apptest.sh` against a demo server: HTTP 77 / 77, native 77 / 77,
  without a bridge 11 / 11 — sample on a first start, note text, a change
  refused and not reaching the bridge, live state replacing the sample, state
  kept, link lost → preset stays with the note, restart without a bridge →
  the kept preset, reconnect.
- Phone (Pixel 6, app 0.1.31), no bridge in reach (POD on the Jetson, which
  has no Bluetooth; Mac bridge stopped): the app starts with 04B "Little Man",
  chain and amp photo drawn, pill "Searching…", note "Not connected · showing
  a sample preset". Seen on a screenshot of the start screen only — nothing
  was tapped on the phone, and the "last preset received" path has not run on
  the phone yet because there is no Bluetooth bridge to connect to right now.
- adb had lost its authorisation (daemon restarted); the user allowed it again.
