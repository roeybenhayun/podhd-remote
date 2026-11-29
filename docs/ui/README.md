# UI: baseline (Line 6 editor) and the replacement

## Baseline — POD HD500 Edit 2018 build

Screenshots rendered by the editor itself (journal 09), in `research/captures/ui/`:

| File | Shows |
|---|---|
| `03-online-fx.jpg` | FX tab: 8 rows of type / model / parameters / on-off |
| `04-online-amps.jpg` | AMPS tab: amp, cab, mic, E.R., second parameter page |
| `05-online-mixer.jpg` | MIXER tab: main mix, Variax, L6 LINK, utilities |
| `06-online-controllers.jpg` | CONTROLLERS tab: pedal assign, footswitches, MIDI assign |
| `07-online-setlists.jpg` | SET LISTS tab: the 8 set lists side by side |
| `08-signal-flow-examples.jpg` | Signal-flow strip for 5 different routings |

Always visible: Send / Receive (selected, set list, all), Inputs, Tap Tempo,
set list + preset list, signal-flow strip.

## Replacement — `app/`

    .venv/bin/python bridge/server.py --demo     # simulated POD loaded from devices/hd500/presets/
    .venv/bin/python bridge/server.py            # real POD over USB (Line 6 driver detached, journal 06)
    open http://localhost:8765/               # add --lan to reach it from a phone on the same Wi-Fi

- `ui/` — the UI: plain HTML/CSS/JS, no build step, phone-first layout.
  It holds no device logic; it renders the state the server sends and posts
  commands. The same files are packed into the Android app.
  - `gear.js` — the artwork (pedals, amps, cabinets, knobs), drawn in CSS/SVG, and the photo variants;
  - `gearimg.json` + `gear/*.webp` — photos of the original gear a model is based on, with credits
    (made by `tools/gearimg/`, see below; optional — without them everything is drawn);
  - `transport.js` — HTTP or the phone's Bluetooth link; in the phone app also the last state kept for when
    there is no bridge (`sample.json` on a first start, made by `tools/mksample.py`; journal 17);
  - `app.js` — views and gestures; `style.css`; `catalog.json` (models, parameters);
  - `phone.html` — phone-sized preview on a desktop: `/phone.html?w=412&h=880#tone/fx7`.
- `bridge/server.py` — HTTP + server-sent events + `POST /api/cmd` (JSON).
- `bridge/hub.py` — `Hub` mirrors the edit buffer and translates commands to
  protocol messages; `SimPod` is an offline POD backed by `devices/hd500/presets/`.
- Screenshots of the result: `docs/ui/new/` (regenerate with `tools/appshots.sh docs/ui/new`).
- UI test: `tools/apptest.sh` runs `ui/selftest.html` in headless Chrome;
  it drives the real page against the demo server (77 checks: taps, swipes,
  knob turns, sheets), once on the HTTP transport and once on the native
  (phone) transport, plus 11 checks of the phone app starting without a
  bridge. It refuses to run unless the server is in demo mode.
- `bridge/ble/link.py` — Bluetooth LE link for the phone app (`bridge/server.py --ble`).

### How it is used (redesign of journal 13)

- **Top**: tap the preset name for the preset list; ⋮ for rename, revert, save. With unsaved changes a bar with **Revert** and **Save** appears (under the header on a phone, in it on a tablet).
- **Signal chain**: swipe sideways to scroll; tap a pedal or amp to put it on
  the stage; tap it again to choose another model; swipe it up or down to
  switch it on/off. Dual-path presets show two lanes, A above B.
- **Stage**: turn the knobs on the gear (drag up or right); press the pedal's
  footswitch or the amp's power switch for on/off. The chips above it open the
  model picker and the block's settings (position, order, footswitch, remove).
  Tap a knob's name to assign an expression pedal and set heel/toe.
  Tap the cabinet for cab model, microphone and cab parameters.
- **Tempo pill** (bottom left): type a tempo, +/−, or TAP. **‹ ›**: previous / next preset.
- **Tabs**: Tone, Presets, Controllers (footswitches, expression pedals), Setup (inputs, backup).

The drawn artwork is original to this project; the layout follows the common
amp-app pattern the user asked for (reference: Spark).

### Photos of the real gear (journals 14, 15)

Where Line 6 names the original a model is based on, the UI shows a photo of it instead of the drawn gear: in the
chain, in the pickers and large on the stage, with a "based on …" line. A pedal
photo is the on/off switch (tap it; grey = off); the knobs are in a panel under
the photo. Models without a photo keep the drawn gear.

- `tools/gearimg/originals.py` — model → original product (sources: Line 6's
  HD amp list and M-series Model Gallery) and the search terms.
- `tools/gearimg/search.py OUTDIR` — finds candidates on Wikimedia Commons and
  makes contact sheets to choose from.
- `tools/gearimg/picks.json` — the chosen file per original, crop and cut-out mode.
- `tools/gearimg/build.py CACHEDIR` — downloads, crops, removes the background,
  writes `ui/gear/`, `ui/gearimg.json` and
  [`image-credits.md`](image-credits.md).
- `picks.json`: only free licences (CC BY, CC BY-SA, CC0, public domain, GFDL), from
  Wikimedia Commons — 43 originals. Authors and licences are listed in the app under
  Setup → Open source (the licence), Photo credits (folded; press the row to open the list), as the licences require.
- `picks_private.json` (journal 15): manufacturer and shop product photos for the other
  54 originals. **Not freely licensed — private use only.** Rebuild with
  `build.py CACHEDIR --free-only` before giving the app or the repository to anyone else.
- Downloads are kept in `tools/gearimg/cache/` (not in git). To redo one photo:
  `build.py tools/gearimg/cache <key>`.
- Coverage: 97 originals, 169 of the 234 model names; the rest are Line 6's own designs.
  Product names and logos visible in the photos belong to their owners.

## Parity checklist

"Sim" = passes the click-through test against the simulator. "Live" = the
message behind it was confirmed on the hardware earlier (journals 03–10).
First hardware run (journal 11): parameter, on/off, amp, mixer, tempo, move and
revert were sent through the app and read back from the unit correctly. The
rest of the table has only been exercised against the simulator.

| Line 6 editor function | New UI | Sim | Message live |
|---|---|---|---|
| Set list / preset list, select preset | preset name drop-down, Presets tab, ‹ › | yes | yes |
| Signal-flow strip | Signal chain of drawn gear: pre, path A/B lanes, mixer, post, amp position | yes | decode checked by eye |
| Drag a block to move it | block settings sheet: Position + Earlier / Later (no drag yet) | yes | edit-buffer write yes; this order numbering no |
| FX type / model | model picker: category chips + grid of pedals | yes | yes |
| FX on/off | footswitch on the pedal, or swipe the chain item | yes | yes |
| FX parameters with units | knobs on the pedal with ms / Hz / dB / %, selectors for menu parameters | yes | yes (2-item menus live, larger ones from stored data) |
| FX tempo sync | SYNC selector on the pedal | yes | yes |
| Remove block (X) | block settings sheet → Remove | yes | not captured from the editor; we load the empty model |
| Amp model, on/off, DRIVE…CH VOL | amp head: picker, power switch, panel knobs | yes | yes |
| Amp page 2: MASTER, SAG, HUM, BIAS, BIAS X | POWER AMP rack under the cabinet | yes | yes |
| Cab model, mic, E.R., LOW CUT, RES LEVEL, THUMP, DECAY | tap the cabinet: Cabinet & microphone sheet | yes | yes |
| Amp before split / dual / after mixer | amp settings chip → Amp position | yes | edit-buffer write yes |
| Mixer level and pan, path A/B | mixer console (knobs) | yes | yes |
| Tap tempo, BPM | tempo pill → BPM field, +/−, TAP | yes | yes |
| Input 1 / 2 source | Setup → Inputs; **Guitar** selectable, the rest listed as placeholders | yes | yes |
| Guitar in-Z | Setup → Inputs | yes | yes |
| Footswitch assign FS1–8, toe switch | Controllers, and in each block | yes | via edit-buffer write (editor's own message not captured) |
| Pedal assign EXP-1/2 with minimum / maximum | tap a knob's name: pedal, heel, toe | yes | yes |
| Rename preset | ⋮ menu → Name | yes | via edit-buffer write |
| Receive all | Setup → Make another backup (dated folder under `backups/` on the bridge) | no (not in the test) | reads yes |
| Save to the device | **Save** in the bar that appears with the first change (or ⋮ → Save…): this slot or any other, with a name | yes | yes (journal 26) |
| Revert | **Revert** in the same bar (asks first) | yes | yes |
| Keep a tone without a POD slot | Save → Save to My tones; Presets → My tones to load or delete (kept on the bridge) | yes | yes |
| Safety backup, restore | Setup → Backup: made once before anything is stored, read-only; Restore… a slot, a set list or everything from it or from a later backup | yes | one slot yes; a set list / everything only on the simulator |
| Send selected / set list / all, files | — | | |
| Inputs setup Preset / Global | — (device-wide setting, left out on purpose for now) | | yes |
| Variax, L6 LINK, tempo-sync / trails utilities | — | | parameter names unknown |
| DT amp class / topology / mode | — | | not decoded |
| MIDI assign | — | | not decoded |
| Rename set lists, copy / reorder presets | — | | needs stored-preset writes |
| Tuner, looper | (not in the Line 6 editor either) | | |

Known rough edges: bass cabs show the guitar microphone names; Synth-O-Matic
WAVE and Seeker STEPS show as 0–100 %; changing a model in the simulator fills
neutral defaults, the real unit supplies its own.
