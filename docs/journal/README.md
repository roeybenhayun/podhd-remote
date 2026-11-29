# Journal

One file per step, in the order things happened, written at the time. Dead
ends are kept. Each entry says what was asked for, what was tried, what was
checked on the hardware and what was not.

- 01–11: the protocol, from the first look at the USB bus to all 512 presets decoded.
- 12–15: the first bridge and phone app, the UI, the gear photos.
- 16–21: the bridge on a Jetson, Bluetooth there, start at power-on, pairing.
- 22–27: versions, the tablet layout, saving to the POD, the bridge without the POD.

## Paths

The entries use the paths of the time. Before the project was published the
directories were reorganised:

| In the journal | Now |
|---|---|
| `tools/podhd.py`, `tools/patch.py` | `devices/hd500/protocol.py`, `devices/hd500/patch.py` |
| `docs/protocol/README.md` | `devices/hd500/README.md` |
| `docs/protocol/*.tsv` | `devices/hd500/tables/` |
| `docs/protocol/bridge-ble.md` | `docs/link-protocol.md` |
| `presets/` | `devices/hd500/presets/` |
| `app/server.py`, `app/versions.py` | `bridge/server.py`, `bridge/versions.py` |
| `app/device.py` | `bridge/hub.py` |
| `app/ble.py` | `bridge/ble/link.py` and `bridge/ble/macos.py` |
| `app/ble_bluez.py` | `bridge/ble/bluez.py` |
| `app/static/` | `ui/` |
| `tools/bridge/` | `bridge/boards/linux/`, `bridge/boards/jetson/` |
| other scripts in `tools/` | `research/tools/` |
| `notes/`, `captures/` | `research/notes/`, `research/captures/` |

Network addresses, network names and logins were taken out of entries 16–20.
The editor's disassembly and symbol dumps that some entries refer to are not
in the repository (`research/README.md`). Version numbers 0.1.N and 0.2.N are
from before publication.
