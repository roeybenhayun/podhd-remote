# 05 — Capturing the editor's own "receive all" (2026-11-18)

First capture of traffic the **editor** originates (everything before was
injected by us). The user clicked the editor's receive-all-presets action while
`tools/podprobe.py` was attached. Log: `captures/03-receive-all.jsonl.gz`
(1044 records, 64 s).

## Sequence the editor uses

1. `0x21 [0]` → `0x22 [0, 0, 0]` — reads global parameter 0 (meaning unknown).
2. 512 × `0x00 [(setlist<<16)|preset]` → `0x01` + 4096 bytes, strictly one at
   a time, setlists 0–7 × presets 0–63, about 8 per second with the debugger
   attached. No retries.
3. 8 × `0x28 [setlist]` → `0x29 [setlist, 16 chars as 4 words]` — setlist names.
4. `0x02 [0xFFFFFFFF]` + 4096 bytes → `0x03 [0]` — the editor writes its copy
   of the edit buffer back to the device and gets a status word.

New facts: `0x29` is the reply to GetSetlistName; `0x03 [status]` is the reply
to WriteTone; writing to index `0xFFFFFFFF` targets the edit buffer (seen from
the editor, not tried by us).

## Results

- **Full backup**: `captures/backup/setlistS-presetPP.bin`, 512 files of 4096
  bytes. Take this as the restore point before any experiment that stores to
  the device.
- Setlist names: Best Of HD500, FX Heavy, Songs / Style, Dual Tones, User 1,
  LIKE SHOW, User 3, User 4.
- The patch the editor wrote back was byte-identical to the edit buffer read at
  the start of the session, and a readback afterwards confirms the device still
  holds it.
- The outbound hook (`SendGBCIMsg`) fired for every editor message, so the
  sniffer side of the harness is verified too.

## Camera

Moved closer by the user. At exposure 40 the preset name, the selected block
and its value are readable ("4B Little Man", "MODULATION / ANALOG CHORUS",
"SPEED 0.30 Hz"). Footswitch LEDs are now out of frame.

## Next

Quit the editor, unload the Line 6 kext, and try the raw USB framing from
journal 02 with libusb.
