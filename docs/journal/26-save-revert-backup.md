# 26 — Saving to the POD, Revert, My tones, a safety backup

Date: 2026-11-21. Asked for: saving a new tone did not work and was hard to
find; make Save visible and check that it works — in the app itself, with an
option to save on the device; for any changed preset an option to save and an
option to go back to the original; and a backup of the set lists that cannot
be changed, to get back to when things go really wrong.

## Is storing safe? First write of a stored preset

Until now `0x02` with a real index (overwrite a stored preset) was only known
from the editor's binary and had never been sent; Save in the app was refused.

Before touching anything: the POD was on User 4 / 01A with an unsaved tone the
user had just built (Heavy Distortion + Ping Pong). Its edit buffer was read
and kept (`backups/2026-11-21_user-new-tone/edit-buffer.bin` on the Mac).

Test with the bridge stopped, `tools/podhd.py` directly on the Jetson. Test
slot: User 4 / 16D (an empty "New Tone", like all of User 4). Every slot that
was written was read first and put back.

| Step | Result |
|---|---|
| write a tone to 7/63 | `0x03 [0]` after 0.15 s, nothing else sent by the POD |
| read 7/63 back | identical to what was written |
| neighbours 7/62, 6/63, 0/63, 7/00 | unchanged |
| edit buffer, current preset | unchanged (still the user's unsaved tone on 7/00) |
| write the original back to 7/63 | ok, reads back as before |
| write the current slot (7/00) with the bytes it already holds | ok; the edit buffer is not reloaded |

So: storing works, it touches exactly one slot, and the POD neither reloads
nor announces anything. Saving to another slot does not move the POD there.

Not looked at: whether a stored preset survives switching the POD off and on.
Nothing suggests it would not (the POD's own Save uses the same store), but
the test slot was put back, so there was nothing left to look at.

## Bridge

- `--allow-store` is gone; storing is on. `--no-store` switches it off.
- **Safety backup**: `backups/original/` on the bridge — all 512 presets, an
  index with a checksum per preset. The first backup ever made on a bridge
  becomes it; the bridge makes it by itself at start when there is none
  (20 s), and refuses to store anything while there is none. Files `r--`,
  folder `r-x`, written under another name and renamed when complete; no code
  path writes to it afterwards. On the Jetson it was made at 16:56 and is
  byte-identical to `presets/` in the repository (journal 11): nothing stored
  on the POD has changed since then. A second copy is on the Mac
  (`backups/pod-original-2026-11-21/`, not in git).
- **`store`** `{setlist, preset, name}` (all optional): renames first if a
  name is given, reads the edit buffer from the unit (not the bridge's copy of
  it), keeps what the slot held in `backups/replaced/` (last 2000), writes,
  reads the slot back, and only then answers. To another slot than the current
  one: selects it afterwards. Writes nothing when the slot holds the same
  bytes already.
- **`restore`** `{backup, scope: preset | setlist | all}`: the same write per
  preset, as a task with progress. If the current slot is among them the POD
  loads it again.
- **My tones** — `tone_save`, `tone_load`, `tone_delete`: copies of the edit
  buffer in `tones/` on the bridge. Loading writes the edit buffer (`0x02
  [0xFFFFFFFF]`), the stored preset stays.
- A command that has to wait for the POD (`store`, `tone_save`) now answers
  with the real outcome; before, every command answered "ok" when it was
  queued. `message_n` in the state, so the same message twice is shown twice.
- `_backup` could leave a task hanging forever after an error; it cleans up now.
- Protocol 2.1 (additions only; app 0.2.17 keeps working with this bridge,
  without the new functions).

Where "saved in the app" lives: on the bridge, not in the phone. Considered
keeping the tones in the phone app's own storage; decided against it because
the phone and the tablet would each have their own list, and the safety backup
(2 MB) has to be on the bridge anyway. The price: a different bridge box
starts with an empty list.

## UI

- With the first change a bar appears: **Unsaved changes · Revert · Save**
  (under the header on a phone, in it on a tablet). Before: a small "edited"
  tag, and Save two taps away under ⋮.
- **Save** opens one sheet: name; *On the POD* — set list and slot (this one
  by default; the note says what gets replaced) and "Save to the POD · 01A";
  *In the app* — "Save to My tones".
- **Revert** asks first, then reloads the stored preset.
- ⋮ has Rename, Revert changes…, Save… (also without changes: copy to another
  slot or to My tones) and "Restore this slot from a backup…".
- Presets: a **My tones** chip after the set lists; tap a tone to load it into
  the current slot, ✕ to delete (asks first).
- Setup → Backup: the safety backup with its date, "Make another backup",
  "Restore…" (backup; this slot / this set list / everything).

## Checks

Simulator: `tools/apptest.sh` 112 / 122 / 16 pass (was 80 / 90 / 16);
`app/ble.py --selftest` ok.

On the POD, through the deployed bridge (HTTP API), in this order:

| Step | Result |
|---|---|
| `tone_save` of the user's unsaved tone | in My tones as "New Tone" |
| `store` to User 4 / 16D as "SAVE TEST" | POD on 16D, name in the list, nothing unsaved |
| change DRIVE, `reload` | value back, nothing unsaved, edit buffer = stored |
| change DRIVE, `store` in place, go to 16C and back | the saved value is there |
| `restore` 16D from the safety backup | 16D is "New Tone" again and loaded |
| back to 01A, `tone_load` | edit buffer byte for byte the user's tone, marked unsaved |
| safety backup afterwards | all 512 checksums still match; `touch` in the folder is refused |

`backups/replaced/` holds the three versions of 16D that were overwritten.
The POD was left as found: User 4 / 01A, the user's tone unsaved in the edit
buffer (and now also in My tones).

Not checked: the new screens on a phone or tablet (the tablet was on USB but
"unauthorized" for adb, the phone not connected — app 0.2.18 is built, not
installed); restore of a whole set list / everything on the POD (512 writes;
simulator only); a stored preset after a POD power cycle.

## Open question from the user: pairing a second device

Today: on the paired device "Pair another device", then "Disconnect", then
Pair on the new one — three steps in the right order. The user's idea: a
deliberate Disconnect opens pairing by itself. Discussed, not built yet;
see the conversation (my proposal: one button "Add a new device" that opens
pairing and lets go in one step, Disconnect stays without side effect, and
the pairing window closes as soon as one device has paired).

## Later the same day: first report from the user

Report: "when saving the tone I do see it's saved on the device but not with
the name I put"; Save should be visible at the top and not under the three
dots; greyed when nothing has changed, lit when a value has; and a Revert
button next to it.

- **The name.** The bridge's record shows one save from a device at 17:13
  (bridge clock): User 4 / 01A, stored name still "New Tone". The devices were
  still on app 0.2.17 (0.2.18 was built but could not be installed: tablet
  "unauthorized" for adb, phone not on USB). In 0.2.17 the ⋮ sheet has a Name
  field with its own Rename button, and next to it "Save to 01A", which sends
  `store` without a name — so typing a name and tapping Save stored the tone
  under the old name. The old Save started working at all because the new
  bridge no longer refuses `store`. The 0.2.18 save sheet sends the typed name
  with the save (checked on the POD above with "SAVE TEST"). Not yet confirmed
  by the user on a device.
- **Save and Revert at the top, always.** The bar no longer comes and goes:
  it is there whenever the bridge listens, reads "No changes" with both
  buttons greyed, and lights up ("Unsaved changes") with the first change.
  Under the header on a phone, in the header on a tablet.
- **⋮** has no Save / Revert of its own any more: Rename, "Save a copy…"
  (another slot or My tones, also for an unchanged preset) and "Restore this
  slot from a backup…".
- Revert goes back to the stored preset (all changes since the last save), it
  is not a step-by-step undo. Asked the user whether a one-step undo is what
  they meant by "revert the last change".

`tools/apptest.sh`: 112 / 122 / 16 pass.

## Power cycle of the POD (user, 18:20 local)

- The user saved a tone as "Testing" to User 4 / 01A from the tablet (app
  0.2.19): the name arrived, POD LCD and app agree. So the name problem was
  the old app's Save button, as assumed.
- Before the power cycle the edit buffer was read and kept. After it the POD
  came back on User 4 / 01A, "Testing", nothing unsaved, **byte for byte the
  same**. A stored preset survives switching the POD off and on.
- **Found on the way**: the app showed blocks named `0x00000000`. The bridge
  process had come back (systemd) as soon as the POD was on USB again, but the
  POD was still starting: the first question (`0x21 [9]`) got no answer within
  2 s — the unit was sending its own start messages (`0x20 [0, 0x2a, 0]`,
  `0x35` pedal positions) — and the start-up read was never tried again, so the
  bridge served an all-zero buffer. This was the open item "real POD
  power-cycle recovery" from journal 19: the process came back, its state did
  not. Restarting the service by hand gave the right state.
- Fix: the start-up read is repeated every second until the POD answers.
  Until then the state carries `ready: false`, commands are refused, and the
  UI keeps what it showed and says "Waiting for the POD HD500 to answer".
  Checked with a simulated POD that is silent for its first 3 s; **not yet
  with a real power cycle**.
