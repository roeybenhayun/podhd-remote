# 15 — Manufacturer and shop photos for the rest

Date: 2026-11-19. Request (answer to the open question of journal 14): "yes, use
manufacturer photos for the rest, it's only for me". Then: "install the latest
build on the phone when it's done", "commit the changes when done".

## 1. What this changes

Journal 14 used only freely licensed photos (43 originals, 83 model names).
This pass adds a photo for every other original Line 6 names: **54 more
originals, 97 in all, 169 of the 234 model names**. The remaining 65 models are
Line 6's own designs with no single original (digital delays and reverbs, Line
6 amps, synth and filter models, …) and stay drawn.

**These 54 photos are not freely licensed.** They are product photos from
manufacturers, shops and used-gear listings and belong to their owners. They
are here because the app is for one person's own use. They are kept apart from
the free ones everywhere:

- `tools/gearimg/picks_private.json` (source URL, page, site, cut-out settings) —
  separate from `picks.json`;
- `"free": false` in `app/static/gearimg.json`;
- their own section in `docs/ui/image-credits.md` and their own wording in the
  app (Setup → Photo credits: "photo from <site>, © its owner, private use only");
- `tools/gearimg/build.py CACHEDIR --free-only` rebuilds without them.
  **Do that before the app or this repository goes to anyone else.** They are
  also in git history from this commit on.

## 2. Paths tried

- Scripted image search from here: a search-engine image page fetched with
  `curl` returned unrelated results (a consent/variant page), not usable as is.
- Four helper agents in parallel (amps; cabs + mics; two batches of effects),
  each with the same brief: find the exact product (a reissue is acceptable and
  must be noted), whole unit, front or top view, plain background, ≥ 500 px;
  download, look at the file, write `<key>.json` with image URL, page and site.
  All 54 came back with a photo. Sources: manufacturers (Marshall, Mesa/Gibson,
  ENGL, Soldano, Dr. Z, Hiwatt, Dunlop/MXR, Boss, API, Neumann, Royer, Coles),
  shops and dealers, and for vintage units used-gear listings (16 from Reverb).
  One helper reported that most shop pages refused the page fetcher and that it
  used an image search and Reverb's public listing API with `curl` instead.
- Five more originals were added to `originals.py` for models the Model
  Gallery calls "inspired by" one unit: Goatkeeper (Pattern Tremolo), Oberheim
  VCF (Obi Wah), Requisite Y7 (Vintage Pre), Tri-Stereo Chorus (Tri Chorus),
  PAiA Roctave Divider (Sub Octave Fuzz). 92 → 97 originals.
- I looked at every downloaded photo on contact sheets before using it, and at
  every cut-out on the app's background afterwards.

## 3. Build changes (`tools/gearimg/build.py`)

- Private picks: `url` / `page` / `site` instead of a Commons `title`; plain
  download; `free: false`; no licence check.
- New cut-out mode `alpha`: use the file's own transparency (manufacturer PNGs).
- `tol` per pick for the "white" mode (how far from the background colour still
  counts as background).
- Cut-out fixes after looking: 14 of the 54 were redone. Typical causes — black
  cab on dark grey (Marshall: cropped rectangle instead), soft drop shadows next
  to the pedal (MXR: crop at the pedal's edge), cream gear on white (lower
  `tol`), reflections under the unit (crop).
- Downloads are now kept in `tools/gearimg/cache/` (git-ignored, 39 MB) instead
  of the temporary folder, so a photo can be re-cut later without fetching it
  again. Some sites only answered a full browser User-Agent; `build.py` sends
  the plain one, so a rebuild without the cache would fail for those.
- `--free-only` checked: gives 43 images / 83 models; the full build gives 97 /
  169 again.
- A full rebuild re-runs GrabCut and gives slightly different edges each time
  (23 of the Commons cut-outs changed). I restored the reviewed files from git
  and corrected the sizes in `gearimg.json`. To change one photo, name its key:
  `build.py CACHEDIR key`.

## 4. UI changes

- Wide photos on a pedal's stage get room above them for the ON/OFF badge (it
  overlapped the photo's corner — open item of journal 14).
- Very wide photos (rack front panels) are shown whole in the chain and the
  pickers instead of being cropped to fill the box.
- Credits card: private photos are listed by source site with "© its owner,
  private use only".

## 5. Known flaws in the photos

- Dealer watermark on the photo: Flying Pan (across the lower face, clearly
  visible), Mu-Tron III (faint, lower edge), Filter Factory (small, mid-panel).
- Not the exact unit: reissues or current versions for the tweed Bassman, Park
  75, Soldano, Hiwatt head and cab, Dr. Z, Marshall basket-weave cab, Micro Amp,
  DOD 250, MXR Flanger, VB-2 and DM-2 (Waza Craft), 6G15 reverb, Flying Pan;
  Orange OR120 for the OR80; Leslie 147A for the 145; ENGL slanted cab; U 87 Ai.
  Each is noted in the credits.
- Real McCoy wah: the photo carries no model marking (RMC wahs share one shell);
  it comes from a page for the RMC1.
- Supro: the listing calls it "S6616 Trojan 1x10"; Line 6 describes a 6x9
  speaker. Model number matches.
- Three-quarter views, not straight: Bogner cab, Real McCoy, Leslie, Supro, U 87.
- Requisite Y7 and Tri-Stereo Chorus: low-resolution front panels cropped out of
  listing photos.

## 6. Checks

- `tools/apptest.sh` against the demo server: 77 of 77 on both transports,
  before and after the last CSS change.
- `tools/appshots.sh docs/ui/new`: all screenshots regenerated, six new ones
  (`phone-photo-stack`, `-rack`, `-combo`, `-pedal2`, `-picker2`,
  `-amppicker2`). I looked at those six plus `phone-photo-cab` and
  `phone-photo-credits`; the other regenerated screenshots were not looked at.
- Phone (Pixel 6, app 0.1.27, 6.3 MB) on the real POD over Bluetooth: connected
  after install; the POD was on preset 03D "Uber Wet" and the stage shows the
  Bogner Uberschall photo with the POD's values. Nothing was sent to the POD
  from the phone in this check.
- Journal 14 §7 follow-up: in this launch the phone did deliver the MTU
  callback twice. The log shows one service discovery, one subscribe and no
  disconnect, so the 0.1.26 fix has now been seen handling the duplicate. The
  scan pacing is still unexercised.

## 7. Open

- Replace the three watermarked photos if cleaner ones turn up.
- The photos differ in angle, lighting and resolution; a uniform look would
  need retouching or a neural cut-out tool (not allowed in this session, see
  journal 14).
- Line 6's own models (65) stay drawn.
