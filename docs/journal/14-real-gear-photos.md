# 14 — Photos of the real gear in the UI

Date: 2026-11-19. Request: "Some of the effects cabs and amps are from well known
brands. Get the real imagery of each FX cab and amp and use it with the existing
ui. This is so that the ui would look more realistic."

## 1. Which real product is each model?

- Amps: Line 6's own table "All HD amp models in order (including HD model
  packs)" (kb.line6.com) — e.g. Blackface Dbl = '65 Fender Twin Reverb,
  Super O = Supro S6616, Mahadeva = Bogner Shiva, PV Panama = Peavey 5150.
- Effects: the Line 6 M5/M9/M13 Model Gallery PDF (the POD HD effects are the
  M-series models). No PDF text tool on this machine (`pdftotext`, `pdftoppm`
  missing), so the text was pulled out with a short script that inflates the
  page streams and applies the fonts' ToUnicode maps. "Based on* …" /
  "Inspired by* …" lines give the original for each model.
- Cabs and mics: the originals named in the POD HD Model Gallery (the cab of
  the matching amp, or the named 4x12).
- Result: `tools/gearimg/originals.py` — 92 originals, 164 of the 234 model
  names mapped (amps incl. their "Pre" versions, cabs, mics, effects). The other
  70 are Line 6's own designs (Line 6 Elektrik, Vetta Comp, the digital delays
  and reverbs, …) or loosely "inspired by" several things; they keep the drawn
  artwork.

## 2. Where the photos come from

Decision for this pass: **only freely licensed photos, from Wikimedia Commons**
(CC BY, CC BY-SA, CC0, public domain, GFDL), with author and licence recorded for
every image and shown in the app (Setup → Photo credits) and in
`docs/ui/image-credits.md`. Manufacturer and shop product photos would look
better and cover more, but they are copyrighted; using them is the user's call
and has not been done.

Paths tried:

- `tools/gearimg/search.py`: Commons search API per original (2–3 queries),
  330 px previews, contact sheets to choose from by eye.
  - First run hit HTTP 429 quickly (API and `upload.wikimedia.org`): Commons
    throttles bursts from clients without a contact address in the User-Agent.
    The user's address is private, so the agent string stays generic and the
    script was slowed down instead: one request at a time, ≥ 1.2 s apart, waits
    as told on 429. The whole search then takes the better part of an hour.
- Background removal: `rembg` (neural cut-out) in a throwaway virtualenv was
  **not allowed** by the session's permission rules, so the cut-outs are done
  with OpenCV, which was already in `.venv`: GrabCut inside a crop rectangle, or
  "remove what is connected to the border" for photos on a plain light
  background. Good on clean shots, not on cluttered ones — those were not used.
- `tools/gearimg/build.py`: downloads the chosen files (1280 px rendition),
  crops, cuts out, resizes to ≤ 720 px, writes WebP with transparency into
  `app/static/gear/`, plus `app/static/gearimg.json` (model → image, credits)
  and `docs/ui/image-credits.md`.

## 3. UI

- `gear.js`: `Gear.setPhotos()`, and photo variants of the pedal, amp head and
  cab. In the chain and the pickers the photo replaces the drawn thumbnail. On
  the stage the photo is the "hero": tap a pedal's photo to switch it on/off
  (greyed when off, ON/OFF badge with LED); the knobs sit in a panel under it
  because the knobs in a photo cannot turn. Amps: photo, then a panel with the
  power switch and knobs. When amp and cab are the same combo (Twin Reverb amp
  with the Twin's 2x12) the photo is shown once.
- "based on …" line under each photo; cab sheet shows the cab and the
  microphone photo when there is one.
- No photo for a model → the drawn gear from journal 13, unchanged.
- `server.py`: `.webp` MIME type (missing in Python 3.8's table).
  `android/build.sh`: copies `gearimg.json` and `gear/` into the APK.

## 4. Result of this pass

- 92 originals searched; usable free photo found for **43** of them
  (`tools/gearimg/picks.json`), which covers **83 of the 234 model names**:
  - amps (13 originals, each also used for its "Pre" version): Twin Reverb,
    Deluxe Reverb, AC15, AC30, JTM45, Super Lead, JCM800, Bogner Shiva,
    Rectifier, Ampeg B-15, Ampeg SVT, Champ, Roland JC-120 — and through them
    the matching cabs (Twin 2x12, Deluxe 1x12, AC15, AC30, B-15, Champ, JC-120);
  - effects (27): LA-2A, Dyna Comp, CS-1, Tube Screamer, RAT, Metal Zone,
    Colorsound, Maestro Fuzz-Tone, Fuzz Face, Tone Bender, Big Muff, Jet
    Phaser, Phase 90, Bi-Phase, Uni-Vibe, CE-1, A/DA Flanger, Whammy, H3000,
    Echoplex (tube and solid-state), Echorec, Memory Man, Space Echo, three wahs;
  - microphones (3): SM57, MD 421, U 67 (shown in the cab sheet).
- Where the photo is a close relative rather than the exact unit (EP-2 for
  EP-1, RE-201 for RE-101, Triple Rectifier head, reissues, a 1953 Champ), the
  credits say so (`note` in picks.json).
- **No usable free photo** (stay drawn): Hiwatt DR-103, Supro, Gibson EH-185,
  tweed Bassman, Divided by 13, Dr. Z, Park 75, Uberschall, ENGL Fireball,
  Soldano SLO-100 (the only photo shows two Soldano heads and it is not clear
  which is the SLO), Peavey 5150 (only a 6505+ combo), GK 800RB, Orange OR80, all the
  4x12 / 8x10 cabs, Micro Amp, Tube Driver, DOD 250, Octavia, Flying Pan, VB-2,
  Dimension D, MXR Flanger, Vibratone, Leslie, Mu-Tron III, Seek Wah, Filter
  Factory, X-911, GR-700, OctaBass, MXR 10-band, API 550B, DM-2, 6G15 reverb,
  Boomerang, Real McCoy, Colorsound wah, MD 409, Coles 4038, Royer 121, U 87.
  Five were built and thrown out after looking at them (ragged cut-out or too
  dark): Ampeg 8x10, Bogner 4x12, Dimension D, MD 409, Soldano.
- Download detail: Commons refuses the *original* file to anonymous scripts
  (HTTP 429 "contact noc@wikimedia.org") but serves the standard renditions
  (1280 / 960 / 500 px), so `build.py` asks for one of those.
- Size: 43 WebP files, 2.5 MB; APK 58 kB → 2.7 MB.

## 5. Checks

- `tools/apptest.sh` (demo server): 77 checks (one new: the amp photos in the
  picker have loaded), all pass on both transports.
- `tools/appshots.sh docs/ui/new`: 8 new screenshots of the photo screens
  (`photo-*`, `phone-photo-*`); the six phone ones and `photo-amp` were looked
  at, `photo-pedal` (desktop) was not. Every cut-out was checked on the two
  preview sheets; ten were re-cropped and five dropped after that.
- The JC-120 and 5150 candidates were first missed (their contact-sheet rows
  were added after I had looked at that sheet) and reviewed afterwards; the
  JC-120 photo was added then.
- Phone (Pixel 6, app 0.1.25, later rebuilt with the JC-120 photo) on the real POD over Bluetooth: chain shows the
  LA-2A for Tube Comp and the Vox wah for Chrome Custom; selecting Tube Comp
  shows the LA-2A large with the POD's THRESH / LEVEL values. Super O (Supro)
  has no photo and is still drawn. Only selection was done on the phone in this
  check — no control was sent to the POD from a photo screen yet.

## 6. Open

- Coverage: 83 of 164 mappable models. The rest needs either other free
  sources or the user's decision to use manufacturer / shop product photos
  (copyrighted; fine for private use at the user's discretion, not for
  publishing the app).
- Cut-out quality is limited by OpenCV GrabCut; a neural matting tool would
  allow more of the Commons photos to be used.
- The ON/OFF badge overlaps the top-right corner of wide photos (rack units).
- Photos differ in angle and lighting; a consistent look would need retouching.

## 7. Found on the way: phone app stuck on "Searching…" after an update

- After `adb install -r` + launch (no force-stop) the app stayed disconnected.
  Phone log: every connection got `onConfigureMTU` **twice**, so
  `BleLink` called `discoverServices()` twice, `onServicesDiscovered` came
  twice, the second descriptor write was refused (busy), `retry()` closed the
  link, and the cycle repeated every ~2.5 s. After six scan starts in 15 s the
  scanner reported an error and the next scan found nothing — Android starves
  apps that start more than 5 scans in 30 s. The app showed "Searching…" for
  good.
- Fix in `android/.../BleLink.java` (app 0.1.26): service discovery and the
  notification subscribe happen once per connection whatever callbacks repeat;
  scans start at most every 7 s; a scan that finds nothing for 25 s is
  restarted.
- Check: 0.1.26 installed the same way (install -r, launch) connected in 2 s
  and shows the POD's preset. In that run the MTU callback came only once, so
  the duplicate-callback path itself has **not** been seen running with the
  fix; the scan pacing has not been exercised either.
- Why the callback doubled: not established. It showed up right after the app
  was replaced while its previous Bluetooth connection was probably still
  open.
