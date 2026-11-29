# 02 — Static analysis of the editor and the kext (2026-11-18)

Goal: get the message vocabulary and data layouts out of the binaries before
touching the device. Tools: `otool -tV | c++filt` (no decompiler available),
`tools/fn.sh` to slice one function, `tools/macho.py` to read data by address.

## Paths tried

| Path | Outcome |
|---|---|
| Install Ghidra / tools via Homebrew | **Dead end.** Homebrew refuses to run here (Command Line Tools too old for macOS 15, git 2.24). Everything below is plain `otool` output. |
| Assume `L6DirectMidiMac` (user-space `WritePipe`) carries the traffic | **Wrong.** It strips MIDI channel nibbles — it is the MIDI path for older PODs. The HD500 path is driver message `0x90000` into the kext. |
| Read the editor's symbol table | **Jackpot.** Names for every protocol method and for the model tables. |
| Read the kext's symbol table | Also unstripped; gives the framing layer below the app. |

## Layers, top to bottom

```
L6X4E_Controller / L6X4E_Patch      app logic, patch buffer
L6GBCIComm                          builds "GBCI" messages (opcode + 32-bit args)
L6DrvMsgProxy::SendMsg(0x90000)     driver message to the kext (IOKit user client)
--- kernel: Line6Audio.kext ---
L6DrvMsgHandler::RecieveL6SPSIMessage
L6FeatureHandlerMTFSPSIGPI          wraps the message in "MTF" fragments
com_line6_driver_bulkpipecomm       bulk OUT 0x01 in 64-byte writes / bulk IN 0x81
```

Line 6 calls the app-level message an **L6SPSI** message and the fragment
container **L6MTF**.

## App-level message (from `L6GBCIComm::SendGBCIMsg`, 0x10001a9ec)

Little-endian 32-bit words:

```
word0 = (dst << 24) | (0x0A << 16) | (nwords_after_word0)      dst = this+0x11 = 0x40
word1 = (opcode << 24) | (src << 8) | seq                       src = this+0x10 = 0x05, seq = this+0x20 = 1
word2.. = arguments
[opcode 0x02 only: 0x1000 bytes of patch data appended]
```

`dst`/`src`/`seq` values were read from the live object later (journal 03).
Inbound messages arrive through `L6SPICallback_static(src, type, nwords, words, ctx)`,
which requires `type == 0x0A` and forwards `words[0] >> 24` as the opcode.

## Opcodes: host → device

Extracted mechanically from every `L6GBCIComm` method (`notes/static/L6GBCIComm.asm`):

| Op | Args | Method |
|---|---|---|
| 0x00 | `[index]` | GetTone — index = `(setlist<<16)|preset`, `0xFFFFFFFF` = edit buffer |
| 0x02 | `[index]` + 0x1000 bytes | WriteTone |
| 0x11 | `[0, slot, modelId]` | LoadModel |
| 0x12 | `[0, from, to]` | MoveModel |
| 0x13 | `[0, slot, 0/1]` | EnableModel |
| 0x14 | `[0, slot, value]` | param `0x3F200000` (special case) |
| 0x15 | `[0, slot, type, paramId, value]` | SetModelParam (older form; controller uses 0x2D) |
| 0x16 | `[which, type, paramId, value]` | SetSysParam |
| 0x20 | `[type, paramId, value]` | SetGlobalParam |
| 0x21 | `[paramId]` | GetGlobalParam |
| 0x27 | `[index]` | SetCurrentPatch |
| 0x28 | `[setlist]` | GetSetlistName |
| 0x2A | `[setlist, 16 chars in 4 words]` | SetSetlistName |
| 0x2C | `[setlist]` | SetCurrentSetlist |
| 0x2D | `[0, slot, type, paramId, value]` | SetP18ModelParamActualValue — **the normal "turn a knob" message** |
| 0x2E | `[0, slot, type, paramId, value]` | …HeelValue (expression pedal minimum) |
| 0x2F | `[0, slot, type, paramId, value]` | …ToeValue (expression pedal maximum) |
| 0x30 | 5 args | SetP18ModelParamControllerAssignment |
| 0x31 | `[0, slot, value]` | param `0x3F200030` (special case) |
| 0x32 | `[0, slot, value]` | param `0x3F200018` (special case) |
| 0x34 | 9 args | SetP18MIDIControllerAssignment |

`type` is 0 = integer, 1 = float (IEEE-754 bits in the value word).
The first argument of most model messages must be 0 (the methods return
`0x80000002` otherwise).

`SetP18ModelParamActualValue` also reroutes two parameters on the cab slots
(slot 1 or 3): `0x3F000000` → SysParam `0x34|B`, `0x3F100000` → SysParam `0x32|B`.

## Opcodes: device → host

From the jump table in `L6GBCIComm::GBCICallback` (`tools/gbci_inbound_table.py`).
Handler names are the first `INotify` slot each case reaches — treat as a
first pass until confirmed live.

| Op | Handler |
|---|---|
| 0x00 | GetToneRequest |
| 0x01 | tone data (reply to GetTone) — `[0x1000 bytes]` |
| 0x02 | WriteToneRequest |
| 0x03 | completion/ack |
| 0x11 / 0x12 / 0x13 | ModelLoaded / ModelMoved / ModelEnabled |
| 0x14, 0x15, 0x31 | ModelParamChange |
| 0x16 | SysParamChange |
| 0x20 | GlobalParamChange |
| 0x22 | reply to GetGlobalParam `[type, paramId, value]` |
| 0x24 | TunerChange |
| 0x25 / 0x26 | AmpClip |
| 0x27 | CurrentPatchChange |
| 0x29 / 0x2A | SetlistNameChange |
| 0x2B | completion of a pending request |
| 0x2C | CurrentSetlistChange |
| 0x2D / 0x2E / 0x2F | ModelParam Actual / Heel / Toe value change |
| 0x30 | ModelParamControllerAssignmentChange |
| 0x32 | ModelParamActualValueChange (short form) |
| 0x33 | DSPOverload |
| 0x34 | MidiControllerAssignmentChange |
| 0x35 | ControllerValueChange (expression pedals / switches) |
| 0x36 | CurrentToneNameChange |

## Patch buffer (`L6P18ToneBuffer`, 0x1000 bytes)

The Objective-C type encoding of `PODX4EditAppDelegate.fAppShell` spells out
the struct. Sizes add up to exactly 0x1000:

```
0x000  char name[32]
0x020  uint32, uint32                     (0x0001000C, 0 observed)
0x028  slot[12], 0x100 bytes each:
         uint32 modelId
         uint32 position word
         uint8  hdr[8]                    hdr[0]=enabled, hdr[4]=footswitch, hdr[7]=param count
         param[12], 20 bytes each:
           uint32 paramId
           union {float,int} value, heel, toe
           uint8 controller; uint8 pad[3]
0xC28  984 bytes: routing, mixer, controllers, MIDI assignments (not decoded yet)
```

Buffer order of slots: amp A, amp B, cab A, cab B, FX 1–8.
**Slot IDs used in messages differ**: 0 = amp A, 1 = cab A, 2 = amp B,
3 = cab B, 4–11 = FX 1–8 (jump table in `L6X4E_Patch::SlotDataFromSlot`).

## Model and parameter IDs

Data tables in the binary, named by symbol:

- FX tables (`DistortionModels`, `DelayModels`, …): `{FourCC, modelId}` pairs
  ending in `{0, 0x7FFFFFFF}`. Model IDs are `0x02CC00NN` where `CC` is the
  category (00 dynamics, 02 delay, 03 modulation, 04 reverb, 05 distortion,
  06 wah, 07 volume/pan, 08 FX loop, 09 pitch, 0A filter, 0C EQ).
  `tools/dump_models.py` prints all 114 with English names from
  `PODX4Edit.lang`.
- `AmpModels`: 96-byte records — model id (`0x0007NNNN`), FourCC, default
  values, parameter FourCCs. Not fully decoded yet.
- `AmpParamNameIDPairs`: DRIVE `0x3F100003`, BASS `0x3F100000`, MID
  `0x3F100001`, TREBLE `0x3F100002`, PRESENCE `0x3F100004`, CH VOL `0x3F100005`.
- FX parameters are numbered `0x3F100000 + n` in knob order.

## Below the app: kext framing (static only, not yet seen on the wire)

`L6FeatureHandlerMTFSPSIGPI::BuildL6MTFFromSPSI` splits the app-level message
into fragments of at most 252 payload bytes, each with a 4-byte header:

```
byte0 = payload length of this fragment (0xFC when full)
byte1 = not written by this function
byte2 = 0x01 first fragment, 0x04 continuation
byte3 = not written by this function
```

`com_line6_driver_bulkpipecomm::DoWrite` then issues the buffer as bulk writes
of 64 bytes each. So a GetTone for the edit buffer should be 16 bytes on the
wire: `0C ?? 01 ??  02 00 0A 40  01 05 00 00  FF FF FF FF`.

**Open:** bytes 1 and 3, the inbound fragment format
(`ManageMTFFragments`), and whether the device needs any handshake first.
