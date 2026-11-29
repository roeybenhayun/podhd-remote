# 13 — UI redesign: drawn gear, signal chain, stage

2026-11-18. Request: raise the UI to the quality of Positive Grid's Spark app
(one screenshot of the Spark Pedal Android app given as the reference; more to
follow).

## What the reference does

From the screenshot and the Spark manuals / reviews:

- top: preset name with a drop-down, a menu;
- a horizontally scrolling signal chain of gear pictures joined by a cable,
  category label under each, the selected one highlighted;
- below: the selected amp or pedal, large, with its own knobs and on/off switch;
- gestures (Spark NEO manual): swipe the chain left/right, swipe a block up or
  down to switch it on/off, double-tap a block to choose another model, turn
  the knobs on the gear;
- tempo pill bottom-left (tap, type, +/−), bottom tab bar.

Sources: manualslib.tech Spark NEO manual, manuals.online Spark 40 manual,
Sweetwater Spark LIVE quick start, Premier Guitar Spark 2 article, Guitar World
Spark Pedal review, effectsdatabase.com Spark Pedal entry. (The Spark Pedal
manual PDF itself returned 403.)

## Decision: same interaction model, original artwork

The layout and gestures above are followed. The pictures are not: nothing is
copied from the Spark app. Every pedal, amp head, cabinet and knob is drawn by
this project from CSS and inline SVG (`app/static/gear.js` + `style.css`), no
bitmaps. A model's look comes from its category, its place in the model list
and its name:

- pedals: 11 category palettes (enclosure colour, ink, knob style), name plate
  typeface per category, stomp switch + LED; wah and volume are rocker pedals
  with a treadle; a few names override the colour ("Red Comp" is red);
- amps: 21 families matched on the model name (tweed, blackface, British gold
  panel, orange, ...), each with tolex colour, grille cloth pattern, panel
  colour, knob style; preamp-only models carry a PREAMP badge;
- cabinets: same families, speaker count from the name (1x12 … 8x10).

The same element is used large on the stage (sized in `em`) and as a thumbnail
in the chain and the pickers (scaled with a CSS transform, so no minimum-font
setting can distort it).

## What changed

- `app/static/index.html` — new frame: preset name drop-down, status, menu;
  content; tempo pill and ‹ › ; bottom tab bar (Tone, Presets, Controllers, Setup).
- `app/static/gear.js` — new: DOM helper + the artwork + the rotary knob
  (drag up/right to turn, arrow keys, `knob._set(v)` for tests).
- `app/static/transport.js` — the HTTP / native transport code moved out of
  `app.js` unchanged, except one fix: reading `window.parent` from a page
  framed by another origin threw and left the page at "Connecting…".
- `app/static/app.js` — rewritten views. Tone = chain + stage. Settings that
  were form fields moved into bottom sheets: model picker (grid of drawn gear
  by category), block settings (position, order, footswitch, remove), parameter
  sheet (value, expression pedal, heel/toe — opened by tapping a knob's name),
  cabinet & microphone, amp position, tempo (type, +/−, TAP), preset menu
  (rename, revert, save).
- `app/static/phone.html` — phone-sized preview in a desktop browser
  (`/phone.html?w=412&h=880#tone/fx7`); the screenshot script uses it.
- Commands, state and the Bluetooth link are untouched: no change in
  `app/device.py`, `app/server.py`, `app/ble.py`, or the Java side apart from
  the background colour. `android/build.sh` copies the two new JS files.

Dual-path presets: the chain splits into two lanes (A above B) inside a cable
loop, with the amp(s) in the lanes when the amp position is "paths".

## Checks

- `tools/apptest.sh`: the click-through test was rewritten for the new page
  (taps, swipe on a chain item, knob turns, sheets, pickers) — 76 checks, all
  pass on the HTTP transport and on the native transport stand-in. One run of
  the native half printed nothing at all (no pass, no fail); three further runs
  of both halves passed. Cause not found — treat as a harness flake until it
  shows again.
- `tools/appshots.sh docs/ui/new`: 17 screenshots, desktop and 412×880, looked
  at one by one. Found and fixed that way: chain not scrolling to the selected
  item (offset measured against the wrong parent), ▾ / ⚙ glyphs rendering as
  dots (now drawn), phone harness stuck at "Connecting…" (cross-origin frame).
- Phone (Pixel 6, app 0.1.22, bridge `--demo --ble`, POD not connected): the
  app shows the new UI over Bluetooth. A touch drag on the amp's DRIVE knob
  (adb swipe) changed the bridge state 44 % → 77 %.
- **Not checked on the phone by touch**: power switch tap, swipe on a chain
  item, double-tap, the sheets. The scripted taps were sent while the app was
  restarting, and then the phone dropped off adb ("unauthorized"). These pass
  in headless Chrome only.
- Not run against the real POD in that session (it was powered off).
- 2026-11-19, POD back on USB: demo bridge stopped, `app/server.py --ble`
  started against the real unit. The first `tools/podhd.py info` timed out
  (unit probably still starting), the second answered. The new page at phone
  size shows the unit's edit buffer ("Little Man", 04B: Super O amp, 1x12
  cab, chain DYN / WAH / AMP / MIXER / EQ …). Read only — no control from the
  new UI has been sent to the real POD yet.
- Phone on USB again but adb reported it "unauthorized" after an adb restart
  until the user accepted the USB-debugging prompt. Then: newest APK installed
  (compact top bar, cab label, 'Demo' text), app relaunched, connected to the
  real-POD bridge over Bluetooth and showed "Little Man".
- Touch checks on the phone against the real POD (adb input, bridge state read
  back after each): tap on the amp power switch → amp A off, again → on; swipe
  up on the DYN chain item → Tube Comp off, swipe down → on; double-tap on the
  selected AMP item → amp picker sheet, closed with ✕, amp unchanged; tempo
  pill → tempo sheet, closed with ✕. Everything left as found.
- Still not checked by touch: choosing a model in a picker, the block / param /
  cab sheets' controls, TAP and ± in the tempo sheet.

## Open

- More reference screenshots are coming from the user; expect another pass.
- Drag-and-drop reordering in the chain (still Position + Earlier / Later).
- Per-model artwork is generic within a category: 114 effects share 11
  palettes. No pictures of the modelled originals.
- Tuner: the POD has one; the message for it has not been looked for.
