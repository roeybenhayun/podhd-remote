# POD HD500 remote

Control a Line 6 POD HD500 from a phone or a tablet, without Line 6 software.

The POD HD500 is edited from a desktop program over USB. This project describes
that USB protocol, and builds on it:

- **the protocol**, written down so a client can be made from scratch;
- **a bridge**: a small Python program that is the USB host for the POD and
  offers it over Bluetooth LE and over the network;
- **a UI**: the signal chain, the gear, knobs you turn with a finger. It runs in
  a browser and inside a thin **Android app**.

![The amp view on a tablet](docs/images/app-amp.jpg)
![Choosing a pedal](docs/images/app-picker.jpg)

```
phone or tablet  <-- Bluetooth LE -->  bridge (laptop or small Linux board)  <-- USB -->  POD HD500
browser          <-- network ------->
```

This is not a Line 6 product and has nothing to do with Line 6. It was made by
studying how the editor talks to one POD HD500, and it has been used on that
one unit. Use it at your own risk; the app makes a read-only backup of all 512
presets before it stores anything on the POD.

## Try it without a POD

    python3 -m venv .venv && .venv/bin/pip install -r requirements.txt
    .venv/bin/python bridge/server.py --demo

Then open http://localhost:8765/. Demo mode is a simulated POD that holds the
presets in `devices/hd500/presets/`.

## With a POD

    .venv/bin/python bridge/server.py            # USB, UI on http://localhost:8765/
    .venv/bin/python bridge/server.py --ble      # the same, plus Bluetooth LE for the phone app
    .venv/bin/python bridge/server.py --lan      # the UI for other machines on the network

On macOS the Line 6 driver holds the POD; detach it first with
`sudo kextunload -b com.line6.driver.xtaudio` (a reboot brings it back). On
Linux there is no Line 6 driver; `bridge/boards/linux/50-podhd500.rules` gives
the bridge's user access to the device.

`devices/hd500/protocol.py` is also a command-line client:
`.venv/bin/python devices/hd500/protocol.py info`.

## Using a desktop or laptop as the bridge

The bridge does not need a dedicated board. With the POD on the computer's USB
port, `bridge/server.py --ble` makes that computer the bridge, and the Android
app finds it over Bluetooth LE by itself.

| Computer | Bluetooth for the app | Notes |
|---|---|---|
| macOS | yes (`bridge/ble/macos.py`) | Detach the Line 6 driver first (above). The first run asks to allow Bluetooth for the terminal. **No pairing and no encryption:** it is meant for development, and anything in Bluetooth range that knows the protocol can send commands. It has had far less use than the Linux bridge. |
| Linux | should work (`bridge/ble/bluez.py`) | The same code as on the board: needs BlueZ and the `python3-dbus` and `python3-gi` packages, the udev rule for USB access, and pairing as on the board. Not tried on a desktop. |
| Windows | no | There is no Bluetooth code for Windows. The UI in a browser is the only option there, and USB access is untested. |

The POD has one USB port, so it is connected to either the computer or the
board. To switch, move the cable; the app connects to whichever bridge is
running.

## The bridge on a small Linux board

    bridge/boards/linux/deploy.sh USER@HOST

copies the bridge to the board, installs the udev rule and a service that
starts at power-on. It then shows up over Bluetooth as **PODHD Link** and is
paired from inside the app. Developed on a Jetson Xavier NX (Python 3.6,
BlueZ 5.48); a Raspberry Pi should need no code changes, but nobody has tried.
`bridge/boards/jetson/` holds what only that board needed.

## The Android app

    android/build.sh          # needs the Android SDK and a JDK, no Gradle

See `android/README.md`.

## Layout

| Directory | What |
|---|---|
| `devices/hd500/` | The POD HD500: protocol reference (`README.md`), client (`protocol.py`), preset decoder (`patch.py`), model and parameter tables (`tables/`), presets |
| `bridge/` | The bridge: HTTP server, the hub that mirrors the POD's state, Bluetooth LE for macOS and Linux (`ble/`), board setup (`boards/`) |
| `ui/` | The web UI, plain JavaScript, no build step |
| `android/` | The phone and tablet app: a WebView around `ui/` plus the Bluetooth link |
| `docs/` | `link-protocol.md` (what the app and the bridge say to each other), `ui/` (what the UI covers), `journal/` |
| `tools/` | Versions, the UI self-test, building the catalog and the gear photos |
| `research/` | The reverse-engineering scripts, notes and captures |

## How it was reverse engineered

`docs/journal/` is the lab notebook: one file per step, in order, dead ends
included. The short version: the editor's binary still had its function names;
its disassembly gave the message vocabulary; a debugger attached to the running
editor logged and injected messages, with a webcam on the POD's display as the
witness; then the same bytes were sent over raw USB with no Line 6 software.
The result is `devices/hd500/README.md`.

## Tests

    .venv/bin/python bridge/server.py --demo &
    tools/apptest.sh                                  # the UI, in headless Chrome
    .venv/bin/python bridge/ble/link.py --selftest    # the Bluetooth framing and the bridge, no radio needed

## Licence

MIT, see `LICENSE`. It covers the code and the documentation written for this
project. It does not cover the gear photos or the factory presets (below).

## Credits

- Line 6, POD and the model names are trademarks of their owners. They are
  used here only to say what this software works with.
- The gear photos in `ui/gear/` are not covered by this project's licence.
  Each one's author, source and licence is listed in
  `docs/ui/image-credits.md`; some are free to reuse, others belong to their
  owners and are shown for identification.
- The presets in `devices/hd500/presets/` are the ones that were on the unit:
  Line 6's factory set lists and a few of the author's own.
- The UI's layout was modelled on Positive Grid's Spark app.
- Built with Claude Code.
