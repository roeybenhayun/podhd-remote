# 06 — Raw USB: standalone control without Line 6 software (2026-11-18)

## Getting the interface

`sudo kextunload -b com.line6.driver.xtaudio` (run by the user in Terminal; the
`!` prompt in Claude Code cannot ask for a sudo password) reported

    kext is in use or retained (cannot unload) (-603946984)

but it had already terminated the kext's IOService objects: the POD vanished
from the CoreAudio device list and `ioreg` shows no `com_line6_*` nodes under
the device. The kext code stays in memory (`kextstat` still lists it), detached.
libusb can now claim interface 1. Replugging the POD or rebooting will most
likely re-attach the driver.

## Framing confirmed on the wire

Hypothesis from journal 02 was right, first try, no handshake needed.

Host → device (`GetGlobalParam 8`), 16 bytes to bulk OUT 0x01:

    0c 00 01 00 | 02 00 0a 40 | 01 05 00 21 | 08 00 00 00

Device → host, 24 bytes from bulk IN 0x81:

    14 00 01 00 | 04 00 0a 05 | 01 40 00 22 | 00 00 00 00 | 08 00 00 00 | 0d 00 00 00

- Fragment header: `[payload_len, 0x00, flag, 0x00]`, flag 1 = first, 4 = continuation.
  The two bytes the kext leaves unwritten work as zero.
- word0 = `(dst<<24) | (0x0A<<16) | words_following`; word1 = `(op<<24) | (src<<8) | seq`
- **Device → host fragments are 60 payload bytes** (one 64-byte packet each):
  a 4104-byte tone reply arrives as 16 + 68×64 + 16 bytes.
- Host → device we send what the kext does: 252-byte fragments, written 64
  bytes per bulk transfer. Only single-fragment messages have been sent raw so far.

## Standalone client

`tools/podhd.py` (pyusb + bundled libusb): fragment reassembly, request/reply,
and the confirmed operations. Replayed everything without the editor:

| Operation | Result (readback over raw USB) |
|---|---|
| read edit buffer | byte-identical to the one read through the editor |
| `enable(7, 0)` / `enable(7, 1)` | slot 7 enabled flag 1 → 0 → 1 |
| `set_param(7, 0x3F100001, 0.25)` | value 0.67 → 0.25 |
| `load_model(7, 0x0200000B)` | model → Red Comp, defaults |
| `select_preset(14)` / `(13)` | "SprechenSieBlues" / "Little Man", globals follow |
| final state | edit buffer byte-identical to the start of the session |

`tools/rawusb.py` is the bare first-contact script, kept for reference.

## Consequence for the bridge

Any host with USB host mode and libusb (Raspberry Pi, or a microcontroller with
a USB host stack) can drive the POD: claim interface 1, write/read two bulk
endpoints, no initialisation sequence. On Linux the `snd-usb-podhd` kernel
driver will bind the device; it needs to release interface 1 or expose it.
