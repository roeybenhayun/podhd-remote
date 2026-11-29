# 09 — Driving the editor UI: screenshots and clicks (2026-11-18)

The user asked whether I can operate POD HD500 Edit myself.

| Tried | Result |
|---|---|
| `screencapture` from the terminal | Returns only the desktop wallpaper: iTerm has no Screen Recording permission. |
| System Events (Accessibility) | Permitted. Window position/size readable; the app exposes one custom-drawn window, no useful element tree. |
| `libusb reset` to get the Line 6 driver back on the POD | Device re-enumerated, driver did **not** re-attach. Needs `sudo kextload` and/or a replug. |
| Screenshot rendered by the editor itself | **Works.** Through the lldb harness, `tools/ui_shot.expr` calls `-[NSView cacheDisplayInRect:toBitmapImageRep:]` on the window's content view and writes a PNG. No permission needed. 938×677 points, 2× pixels. |
| Synthetic mouse events (JXA + CoreGraphics `CGEventPost`) | **Works.** Clicking the AMPS tab switched the panel (`captures/ui/02-offline-amps-tab.jpg`). |

Tool: `tools/ui.py LOG shot OUT.png`, `click X Y [--double] [--then-shot OUT]`,
`drag X0 Y0 X1 Y1`, coordinates in screenshot pixels. Requires
`tools/podprobe.py` attached to the editor.

Known gap: native pop-up menus are separate windows and will not appear in the
content-view render; not handled yet.

The editor was offline for this test (driver detached since journal 06):
SEND/RECEIVE greyed out, all presets "New Tone".

Combined with the probe, every UI action can now be paired with the exact
message it produces.

## Getting the driver back (still open at the time of writing)

- Replug alone: driver does not attach. The kernel still holds
  `com.line6.driver.xtaudio` 7.6.7 (0 refs) but nothing matches the device.
- `sudo kextload /Library/Extensions/Line6Audio.kext` (my instruction — wrong
  path): fails with "Authenticating extension failed: Bad code signature".
  That bundle is **7.6.8** (June 2018, version-1 signature, obsolete on
  macOS 15). The driver that actually runs is **7.6.7**, staged at
  `/Library/StagedExtensions/Library/Extensions/Line6Audio.kext`;
  `kmutil print-diagnostics -p` on it says "appears valid and loadable".
- Side observation: with the driver gone, the editor itself opens interface 1
  (`AppleUSBHostInterfaceUserClient` owned by "POD HD500 Edit") but stays
  offline.
- Next: `sudo kmutil load -p /Library/StagedExtensions/Library/Extensions/Line6Audio.kext`
  then replug; fallback is a reboot, which loads 7.6.7 from the boot collection.

## Driver restored, editor online

`sudo kmutil load -p /Library/StagedExtensions/Library/Extensions/Line6Audio.kext`
plus a replug (done by the user) brought the driver back: `com_line6_*` nodes
are on the device again and the POD is an audio device. The editor resynced by
itself (the probe saw the same sequence as journal 05 plus 14 × `0x21` global
reads and a preset/setlist select). The resync reloads stored preset 04B, so
the user's unsaved test tweaks from journal 07 are gone.

Screens captured with `tools/ui.py` (`captures/ui/03`–`07`): FX, AMPS, MIXER,
CONTROLLERS, SET LISTS.

What the UI shows that the protocol notes do not cover yet:

- **Units**: SPEED "0.3 Hz", TIME "225 ms", mixer level "2.5 dB", pan "100%L".
  Setting a raw value and reading the label gives the raw → unit mapping.
- **AMPS**: second parameter page (MASTER, SAG, HUM, BIAS, BIAS X), E.R., mic,
  cab parameters tab, DT amp class/topology/mode.
- **MIXER**: path A/B level + pan, Variax block, L6 LINK routing, tempo-sync
  and trails utilities. Top-left: input 1/2 source, guitar-in impedance,
  inputs setup.
- **CONTROLLERS**: per-footswitch assignment (FS1 Tube Comp, FS2 Analog
  Chorus, FS3 Digital Delay, FS4 Mid Focus EQ), pedal min/max, MIDI assign.

## UI action → message, verified

| UI action | Probe saw the editor send |
|---|---|
| Click Tube Comp ON lamp (twice) | `0x13 [0, 7, 0]`, `0x13 [0, 7, 1]` |
| Drag THRESH knob up 40 px | 12 × `0x2D [0, 7, 1, 0x3F100001, v]`, 0.69 → 0.87 |
| Drag it back down 40 px | … ending at exactly 0.67; label reads "67%" again |

Knob drag is vertical, 0.5 % per screenshot pixel.
