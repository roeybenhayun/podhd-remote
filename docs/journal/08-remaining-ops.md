# 08 — The static-only operations, tried on the hardware (2026-11-18)

Raw USB, `tools/podhd.py`. Method for every step: send, read the edit buffer,
word-diff against the previous read (`tools/tonediff.py`). The edit buffer was
saved first and written back at the end (byte-identical). Raw log:
`captures/exp05-static-ops/log.txt`.

| Sent | Effect in the edit buffer | Device said |
|---|---|---|
| `0x2E [0, 7, 1, 0x3F100001, 0.1]` | that parameter's **heel** 0.5 → 0.1 | nothing |
| `0x2F [0, 7, 1, 0x3F100001, 0.9]` | its **toe** 0.5 → 0.9 | nothing |
| `0x30 [0, 7, 0, 0x3F100001, 2]` | controller byte 0 → 2 (EXP-2); value jumped to 0.9 = toe | `0x2D/0x2E/0x2F` for this parameter *and* for the other EXP-2 parameter (slot 11 volume pedal) — the device re-applies the pedal position |
| `0x30 [0, 7, 0, 0x3F100001, 0]` | controller byte back to 0 | nothing |
| `0x14 [0, 10, 5]` (Digital Delay) | slot `hdr[1]` 0 → 5; TIME value/heel/toe all set to 0.3035 (derived from note + tempo) | nothing |
| `0x14 [0, 10, 0]` | `hdr[1]` → 0 (time value stays) | nothing |
| `0x16 [0, 1, 0x17, 100.0]` | tempo float at `0xD58` 128.48 → 100.0 | nothing |
| `0x20 [0, 9, 1]` | **setlist switch**: `0x23`, `0x2C [1]`, `0x27 [13]`, new buffer ("Moldy But Goodie" = setlist 1 preset 13) | as listed |
| `0x12 [0, 7, 6]`, `[0, 7, 3]`, `[0, 7, 0x05000003]`, `[0, 0x05000002, 0x05000003]` | **nothing** | nothing |

## Moving a block

`0x12` does nothing in any argument form tried. The editor does not use it
either: `L6X4E_Controller::MoveModel` calls `L6X4E_Patch::SetDSPSlot` (writes
the slot's **position word**, patch offset slot+4) and then `WriteTone` to
`0xFFFFFFFF`; `L6GBCIComm::MoveModel` has no caller. Doing the same over raw USB
(swap the position words of FX3 and FX4, write the buffer) is accepted with
status 0 and reads back swapped. Not verified by eye — the camera is out of
position — only by readback.

Position words in this patch: FX1–4 `0x0500000N` (N = 0, 1, 3, 2), FX5–8
`0x0505000N` (4, 6, 7, 5), amp A `0x05070005`, cab A `0x05070006`, amp B
`0x05080000`, cab B `0x05080003`. Reading: low word = position in the chain,
byte 2 = section (0 pre, 5 post, 7 path A, 8 path B). Section meaning is an
inference from one patch.

## Other things learned

- Slot `hdr[1]` = tempo-sync note value (0 = off). The note table (which
  number is a quarter, dotted eighth, …) is not decoded.
- The parameter's controller is the low byte of the word after `toe`; the other
  three bytes are leftovers, not data.
- `0x35 [0, 2, v]` from the on-board pedal fits "controller 2 = EXP-2": in this
  patch the pedal was driving the volume pedal block, which is assigned to EXP-2.
- `tools/tone.py` now shows only the `hdr[7]` live parameters, with heel/toe,
  controller, footswitch and sync decoded.

## Client

`podhd.py` gained `set_pedal_range`, `assign_controller`, `set_tempo_sync`,
`set_tempo`, `move`, `write_tone`.
