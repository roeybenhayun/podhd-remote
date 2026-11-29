# 03 — Live probing through the editor (2026-11-18)

Goal: see real messages and prove we can make the hardware do things.

## Approach

`tools/podprobe.py` attaches lldb to the running editor and:

- logs every outbound (`L6GBCIComm::SendGBCIMsg`) and inbound
  (`L6SPICallback_static`) message via auto-continuing breakpoints;
- accepts commands (`tools/podcmd.py`) that call `SendGBCIMsg` on the app's own
  `L6GBCIComm` object with an opcode and arguments we choose.

The editor becomes a proxy: no USB access or kext knowledge needed.
The live object is found as `[NSApp delegate]` → `fAppShell` (ivar offset 24) →
scan for the `L6GBCIComm` vtable.

The webcam is the independent witness: `tools/experiment.py` sends a message,
waits, and saves a photo per step.

## Dead ends and fixes along the way

| Problem | Resolution |
|---|---|
| USB capture via `XHC20` | Not available (SIP on, no sudo). |
| `libusb` claim of interface 1 | `Access denied` — the Line 6 kext holds it exclusively. Raw-wire tests need the kext unloaded (sudo) or another host. |
| lldb attach "did not stop" | Attach takes ~15 s on this OS with Xcode-12-era lldb, and the first stop is not delivered as a listener event; poll `process.GetState()` as well. |
| `[NSApplication sharedApplication]` in expressions | No ObjC type info in this lldb; call `objc_msgSend` by hand. |
| Webcam frame of the LCD pure white | Auto-exposure. `tools/cam_exposure.py` sets manual exposure with raw UVC control requests (pyusb's high-level call tries to claim the interface, so it uses the backend directly). Exposure 40 (= 4 ms) works. |
| Footswitch LED "off" in a photo while the effect was on | LEDs are multiplexed; a 4 ms frame can miss them. Photos are now the per-pixel max of 12 frames. |
| LCD text not readable | Camera is ~270 px across the LCD and out of focus at this distance. Good enough for LEDs and coarse layout; moving the camera closer would allow reading values. |
| First idle capture empty | Correct: the link is silent when nothing changes (no polling). |

## Results

All sent through the editor to the device; log in `captures/02-probe.jsonl`.

1. **Read a stored preset** — `op 0x00 [0x00000000]` → `op 0x01` + 4096 bytes,
   patch "bass1" (`captures/tones/setlist0-patch00.bin`).
2. **Globals** — `op 0x21 [8]` → `op 0x22 [0, 8, 13]`; `op 0x21 [9]` →
   `op 0x22 [0, 9, 0]`. Global 8 = current preset index (13 = "04B"),
   global 9 = current setlist.
3. **Read the edit buffer** — `op 0x00 [0xFFFFFFFF]` → patch "Little Man",
   which is what the LCD shows (`captures/tones/editbuffer-initial.bin`).
   Decoded with `tools/tone.py`: Tube Comp on FS1, Analog Chorus on FS2,
   Digital Delay on FS3, Mid Focus EQ on FS4, Chrome Custom wah on EXP-1
   (heel 0.0 → toe 0.8), Volume Pedal on EXP-2.
4. **Bypass an effect** — `op 0x13 [0, 7, 0]` / `[0, 7, 1]` (slot 7 = Tube
   Comp). FS1's LED goes off and on in step, twice; FS2 stays lit.
   Photos: `captures/exp01-enable/`. No reply message from the device.
5. **Set a parameter** — `op 0x2D [0, 7, 1, 0x3F100001, 0.5]`. Reading the
   edit buffer back shows exactly one changed float (slot 7, param 0,
   0.67 → 0.50). Restored to 0.67; buffer byte-identical to the original.

Header bytes read from the live object: `dst = 0x40`, `src = 0x05`, `seq = 1`.
Replies carry `word0 = 0x01004001` for tone data (opcode 0x01, then
`00 40 01`).

## What this establishes

- The opcode table from static analysis is right for 0x00/0x01, 0x13, 0x21/0x22, 0x2D.
- Slot numbering and the patch layout are right.
- Parameter values are plain floats, 0.0–1.0 for knobs.
- Changes go to the edit buffer only; nothing stored on the device was modified.

## Next

- Map every model's parameter list (names, ranges, int vs float) from the
  binary's tables.
- LoadModel / MoveModel, preset and setlist switching, with photos.
- Listen for device-originated messages while someone turns a knob on the unit.
- Raw USB: confirm the MTF framing on the wire once the kext is out of the way.
