# 07 — What the POD sends on its own; writing the edit buffer (2026-11-18)

All over raw USB with `tools/podhd.py`; the user operated the unit.

## Bug found: reader crash under bursts

First listen (`captures/04a-device-events-crashed.txt`) died with
`USBError: [Errno 5] Input/Output Error` in the middle of an expression-pedal
sweep. Cause: `recv()` passed its *remaining* time as the libusb read timeout,
so near the deadline reads had timeouts of a few ms; on macOS a timed-out bulk
read aborts the pipe, which races with incoming packets. Fix: one reader thread
owns bulk IN with a fixed 1 s timeout and feeds a queue; non-timeout errors are
counted, the halt is cleared, and the partial message is dropped. Verified with
40 back-to-back tone reads (2.1 s, 0 errors) and a 217-message pedal sweep.

## Device-originated messages (`captures/04b-device-events.txt`, `tools/events.py`)

| Action on the unit | Messages |
|---|---|
| FS1 (Tube Comp, slot 7) | `0x13 [0, 7, 0]` / `[0, 7, 1]` |
| DRIVE / BASS / MID / TREBLE / PRESENCE / VOLUME knobs | streams of `0x2D [0, 0, 1, id, float]` with id `0x3F100003 / …00 / …01 / …02 / …04 / …05` — matches `AmpParamNameIDPairs` |
| MASTER knob | nothing (not part of the patch) |
| Expression pedal | `0x35 [0, 2, float]`, 0.0–1.0, ~55–100 msgs/s. Controller index 2 (which pedal that is: not determined) |
| Pedal toe switch | no message seen |
| Knob 1 under the LCD (model select on the highlighted block, slot 9) | `0x13 [0, 9, 1]`, `0x11 [0, 9, 0x020A001D]` (Voice Box), then `0x11 [0, 9, 0x02090004]` (Bass Octaver), each followed by `0x13 [0, 9, 1]` |
| Bank up / down footswitches | nothing (they only arm a bank until A–D is pressed) |
| TAP | `0x16 [0, 1, 0x17, float BPM]` — 105.8 … 133.3 … 128.48 |

So the device reports local changes with the **same opcodes** a host uses to
command it; a controller app can mirror the hardware without polling.
`0x16` with id `0x17` is tempo in BPM.

Readback afterwards (`captures/tones/editbuffer-after-user-test.bin`) agrees:
six amp values changed, slot 9 is Bass Octaver, and the float at patch offset
`0xD58` went 120.0 → 128.48 (tempo). One more byte changed at `0xC32`
(87 → 106), meaning unknown.

## Writing the edit buffer (multi-fragment host → device)

`0x02 [0xFFFFFFFF]` + 4096 bytes, sent as 17 fragments of ≤ 252 bytes in
64-byte bulk writes (exactly what the kext does):

1. wrote the buffer back unchanged → `0x03 [0]`, readback identical;
2. wrote it with the name changed to "RAW USB TEST" → `0x03 [0]`, readback
   shows the new name and nothing else changed;
3. wrote the original back → identical again.

Stored preset 13 still equals the backup. Writing to a stored index (anything
other than `0xFFFFFFFF`) has **not** been tried.

The LCD photo for step 2 was unusable: the camera had moved since the last
calibration, so this result rests on readback only.

## Device state at the end

The edit buffer holds the user's own test changes (amp knobs, Bass Octaver in
slot 9, tempo). Nothing stored was modified. `podhd.py preset 13` reloads the
stored "Little Man".
