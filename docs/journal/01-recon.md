# 01 — Recon (2026-11-18)

What is connected, what software talks to it, and which capture approaches are
open on this machine.

## USB device

- `POD HD500`, VID `0x0e41` (Line 6), PID `0x414d`, USB 2.0 high speed, address 4.
- Device class `ff/ff/ff` (fully vendor specific), 1 configuration.
- Interface 0 `"Audio"` — vendor class, alt setting 1 active, 2 endpoints
  (isochronous audio). Claimed by kext class `com_line6_audio`.
- Interface 1 `"User"` — vendor class, alt setting 0, 2 endpoints. Kext class
  `com_line6_driver_bulkpipecomm` matches it (personality `PODHD500Bulk`), **and**
  the editor process holds an `AppleUSBHostInterfaceUserClient` on it — i.e. the
  editor opens this interface from user space through IOKit's `IOUSBLib`.
- Not exposed as a CoreMIDI device (`system_profiler SPMIDIDataType` is empty)
  even though `Line6MIDI.plugin` is installed. It is exposed as a 2-in/2-out
  CoreAudio device.

Full dump: `notes/static/ioreg-podhd500.txt`.

## Software on the host

- Editor: `/Applications/Line6/POD HD500 Edit.app`, bundle id `com.line6.podx4edit`,
  Mach-O x86_64, signed 2018 with `flags=0x0` (no hardened runtime, no library
  validation). Links only system frameworks (Cocoa, IOKit, CoreMIDI) + libstdc++.
- The binary is **not stripped**: 4,391 named functions, C++ names intact.
  Saved demangled to `notes/static/editor-symbols.txt`.
- Resources: `App.imb` (25 MB, `XGIM` container of PNGs — UI artwork only),
  `PODX4Edit.lang` (XML string table, copied to `notes/static/`). The string
  table has groups `MDLS` (model names keyed by 4-char codes such as `aBDN` =
  "Blackface Dbl Nrm"), `PRMS` (parameter names, e.g. `DRIV` = "DRIVE") and
  `CTGR` (effect categories).
- Internal product codename appears to be **"X4"** / **"P18"** (`L6X4E_*`
  classes, `L6P18ToneBuffer`).

## Layering seen in the symbols

```
GUI panels (L6X4E_AmpPanel, L6X4E_ModelPanel, ...)
  L6X4E_Controller        SetModelParam / LoadModel / EnableModel / MoveModel ...
  L6X4E_Memory, _Patch    8 setlists x 64 patches, L6P18ToneBuffer = one patch
    L6GBCIComm            "GBCI" messages: SendGBCIMsg(uchar op, uint* args, uint n, void* data)
      L6DrvMsgProxy       SendMsg / SendGetMsg / callbacks
        L6DrvMsgServiceMac
          L6DirectMidiMac     DoSyncWrite / SendMIDIBytes / DoRead / HandleInput  <- raw USB bytes
          (or L6KernelDirectMidiServiceMac via the kext's kl6drvmsg user client)
```

`L6GBCIComm` method names give the message vocabulary up front:
`SetModelParam(Int|Float)`, `LoadModel`, `MoveModel`, `EnableModel`,
`SetSysParam`, `SetGlobalParam`/`GetGlobalParam`, `SetCurrentPatch`,
`SetCurrentSetlist`, `GetTone`, `WriteTone`, `Get/SetSetlistName`,
`SetP18ModelParam{Actual,Heel,Toe}Value`, `SetP18ModelParamControllerAssignment`,
`SetP18MIDIControllerAssignment`, plus a `GBCICallback` for inbound messages.

An Objective-C type-encoding string in the binary leaks the in-memory layout of
the app shell, including the patch buffer: 32-char name, then arrays of 2, 2 and
8 slot records, each with 12 parameter records of
`{uint id; union{float,int} value; union heel; union toe; 4 bytes}`.

## Capture options considered

| Option | Verdict |
|---|---|
| Wireshark on `XHC20` (macOS USB capture) | **Blocked.** Needs `sudo ifconfig XHC20 up` and, on current macOS, SIP disabled. No passwordless sudo, SIP on. No `XHC*` interface listed. |
| Attach `lldb` to the running editor, breakpoint on `L6DirectMidiMac::DoSyncWrite` / `HandleInput`, dump buffers | **Preferred.** Developer mode on, user in `_developer`, app unhardened, symbols present. No relaunch needed. |
| `DYLD_INSERT_LIBRARIES` interposer | Viable fallback (app unhardened) but needs relaunch and vtable hooking. |
| Static disassembly (`otool -tV`, later Ghidra) | In parallel, to explain what the captured bytes mean. |
| Talk to interface 1 ourselves with libusb | Later (phase 4). Open question: does the kext's `bulkpipecomm` hold the interface exclusively when the editor is closed? |

## Tooling state

Present: `lldb`, `otool`, `nm`, `clang` 12, `tshark`, Homebrew, Python 3.7 (anaconda) / 3.8 (system).
Missing at start: camera capture CLI, `libusb`, `pyusb`, Ghidra. Installing `imagesnap` + `libusb` via Homebrew.

## Next

1. Attach lldb and log raw USB traffic + GBCI calls while idle, then while one
   knob changes.
2. Disassemble `L6GBCIComm::SendGBCIMsg` to get the message framing.
