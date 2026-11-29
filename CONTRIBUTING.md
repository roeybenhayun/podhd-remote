# Contributing

The directories follow the two things most likely to be swapped: the **device**
and the **hardware the bridge runs on**.

## Another device

A new directory under `devices/`, next to `hd500/`, with:

- the USB ids and the message code (what `hd500/protocol.py` is),
- the preset format (what `hd500/patch.py` is),
- the model and parameter tables.

An HD500X or HD Pro probably shares most of the HD500's protocol. An X3 or an
XT is a different protocol. The bridge's hub (`bridge/hub.py`) imports the
HD500 modules directly today; the interface between a device and the hub
should be designed when a second device exists, with both in hand.

How the HD500 was mapped is in `docs/journal/` and `research/`.

## Another board for the bridge

Anything that runs Linux, Python 3.6 or newer and BlueZ uses the bridge as it
is. Add `bridge/boards/<board>/` with what that board needs beyond
`bridge/boards/linux/` (setup notes, drivers, a firmware loader).

Another operating system or radio stack is one more file in `bridge/ble/` with
a `Peripheral` class like the ones in `macos.py` and `bluez.py`, chosen in
`make_peripheral()` in `link.py`.

A microcontroller (ESP32 and the like) is a bigger step: the bridge decodes
presets and sends the UI ready-made state, so that logic would have to be
written again in C or moved into the app. `docs/link-protocol.md` is the
contract between the app and any bridge.

## The UI and the app

`ui/` is plain JavaScript with no build step. The Android app copies it at
build time, so a UI change needs no Java.

`ui/catalog.json` is generated: edit the tables in `devices/hd500/tables/` and
run `tools/build_catalog.py`.

## Before sending a change

    .venv/bin/python bridge/server.py --demo &
    tools/apptest.sh
    .venv/bin/python bridge/ble/link.py --selftest

Both run without a POD. Say in the pull request what you tried on real
hardware and what you did not.

## Versions

`tools/version.sh app | bridge | protocol`. The app and the bridge count the
commits that touched them. The link protocol's number is raised by hand, in
`bridge/versions.py` and `ui/transport.js`, when the commands or the state
change.
