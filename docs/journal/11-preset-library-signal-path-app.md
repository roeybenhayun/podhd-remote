# 11 — Named preset library, signal path, and the replacement UI (2026-11-18)

## Backup with names

- Second full sync (512 × GetTone) compared with the first: identical, 512/512.
- `tools/export_presets.py` → `presets/<N - Set list>/<01A Name>.bin` (exact
  device bytes) + `.json` (decoded), `index.tsv`, `index.json`,
  `signal-paths.txt`. Nothing on the unit was written.

## Signal path

Looked at the position word of every slot across presets with different
routings and compared with the editor's signal-flow strip for five of them
(`captures/ui/08-signal-flow-examples.jpg`): zones 0–5 for FX, zone 7/8 for the
amps, low word = order. Table in `docs/protocol/README.md`. The earlier guess
("7 path A, 8 path B" for FX) was wrong: 7/8 are the amp slots only.
`tools/patch.py` decodes it; all 512 presets decode with no unknown model,
parameter or zone.

## Catalog

`tools/build_catalog.py` joins the TSV tables into `app/static/catalog.json`
(models, parameters with ranges/units, menus, amps, cabs, mics, system
parameters). Input sources other than Guitar are flagged `placeholder`.

Menu type 23 (Pattern Tremolo STEP) has generated numeric items. The presets
hold only multiples of 1/18 for it → 19 items (Mute, 1–16, Full, Skip) and
float menus are index/(n−1). Types 7 and 19 are left as plain 0–1 controls.

## The app

Choice: plain web UI + small Python server. No Flutter/Dart here, Homebrew is
unusable on this machine, and a web UI can be wrapped for Android/iOS later
with the transport swapped underneath. The UI only knows the JSON state and
the command list, so the server side can be replaced by BLE or a native USB
layer without touching the views.

- `app/device.py`: `Hub` keeps a copy of the edit buffer, applies commands to
  it with the `patch.py` editors, sends the matching message, and applies
  device-originated messages (footswitch, knobs, pedal, tap, preset change).
  Things without a known message (move, footswitch assign, rename, amp
  position) go out as a WriteTone to the edit buffer, like the editor's move.
- `SimPod`: same messages, backed by `presets/`, nothing written to disk.
- Storing to a preset slot is refused unless the server is started with
  `--allow-store`; it has never been tried on the hardware.

### Things that went wrong

- Headless Chrome never finished a screenshot while the page held the event
  stream open. Added `?poll` (state polling) for screenshots and the test.
- First screenshots were taken before the data arrived → `--virtual-time-budget`.
- Headless Chrome will not lay out narrower than ~500 px → phone shots render
  the app in a 400 px iframe.
- Two CSS classes named `tag` collided (lane label / table chip).
- The first version of the UI test clicked buttons from the previous render
  (it waited for the server state, not for the redraw) → wait on the page.
- The EXP panel stays open when the model changes and its menu was picked up
  by the test as a parameter menu → select direct children only.

### Result

`tools/apptest.sh`: 50 passed, 0 failed (simulator). Screenshots in
`docs/ui/new/`. Parity checklist and what is missing: `docs/ui/README.md`.

Not done: running the app against the real unit. The Line 6 driver was
attached (editor online) for this whole step; raw USB needs it detached.
Driving the driver through its IOKit user client, so the app and POD audio can
coexist on the Mac, was looked at (the editor uses `IOServiceOpen` /
`IOConnectCallMethod`) and left for later.

## First run against the hardware (same day)

Editor quit, `sudo kextunload -b com.line6.driver.xtaudio` → the usual "kext is
in use or retained" error, and as before the driver had let go of the device
anyway. `app/server.py` (no `--demo`) started in USB mode and showed 04B
"Little Man" with the right path.

Sent through the app's command API, then re-read the edit buffer from the unit
after each group:

- Tube Comp THRESH 67 → 25 %, Tube Comp off, amp DRIVE 44 → 60 %, mixer level A
  2.5 → 0.0 dB, tempo 120 → 96 BPM: all read back as set.
- Move Digital Delay from post to the end of pre (edit-buffer write with the
  order numbers re-issued 0–7): read back as `pre [1,2,4,3,7]`, `post [5,8,6]`.
  So the unit keeps the re-numbered layout. Not listened to.
- Revert (reselect the preset): back to the stored values, not marked edited.

Nothing stored was written. Still untested on hardware: the click-through UI
test (it refuses to run outside demo mode), model changes through the app,
footswitch assignment, rename, backup button, device-originated events
reaching the page, Save.
