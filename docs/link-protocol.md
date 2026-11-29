# Bridge link over Bluetooth LE — phone app ↔ bridge

```
 phone app (UI)  ⇄  Bluetooth LE  ⇄  bridge (laptop or Jetson: bridge/server.py --ble)  ⇄  USB  ⇄  POD HD500
   JSON commands / state               hub.Hub = translation layer              POD protocol (README.md)
```

The phone never sees the POD's own protocol. It sends the same JSON commands
the web UI posts to `/api/cmd` and receives the same state object the web UI
gets from `/api/events`. `bridge/hub.py` (`Hub`) translates in both directions:
commands → POD messages, and POD messages (footswitch, knob, pedal, tap, preset
change) → state updates.

**Protocol version: 2.0** (`PROTOCOL` in `bridge/versions.py` and `ui/transport.js`; history in
`versions.py`). MAJOR.MINOR for the commands and state below — the same over HTTP — and for how they
travel over Bluetooth: MAJOR changes when an app and a bridge with different numbers may not work
together, MINOR for additions the other side can ignore. The bridge reports it in every state
(`protocol`) and answers `hello` with it; the app shows a warning under Setup when the MAJOR numbers differ.

Implementation: `bridge/ble/link.py` (bridge side; radio through macOS CoreBluetooth, or BlueZ on Linux in
`bridge/ble/bluez.py`, journal 18) and `android/`
(phone side: `BleLink.java`, `Framing.java`). Status tags as
in `devices/hd500/README.md`.

## GATT

The bridge is the peripheral (GATT server); the phone is the central.

| | UUID | Properties |
|---|---|---|
| Service | `7A1E0001-5F2B-4C1D-9A3E-50D0D500B1E0` | advertised, with local name `PODHD Link` (`POD HD500` before journal 21) |
| RX — phone → bridge | `7A1E0002-5F2B-4C1D-9A3E-50D0D500B1E0` | write, write without response |
| TX — bridge → phone | `7A1E0003-5F2B-4C1D-9A3E-50D0D500B1E0` | notify |
| INFO — pairing wanted | `7A1E0004-5F2B-4C1D-9A3E-50D0D500B1E0` | read; only on a bridge that wants the phone paired. Value: `{"pair":1,"open":1}` (`open` 0 = no new devices right now) |

The phone connects, requests a large MTU, pairs if the bridge wants that and it
has not yet (next section), subscribes to TX, sends the shell's `link` message
as a write **with** response, and after that succeeded the page's `hello`.
Everything after `link` is written without response.

## Pairing (Linux bridge, journal 21)

Still Bluetooth LE — "pairing" here is LE bonding: the phone lists the bridge
under its paired devices and every connection is encrypted.

- RX carries the BlueZ flag `encrypt-write`: writes on an unencrypted link are
  refused (a write with response gets "insufficient encryption", after which
  Android encrypts the link of a paired device and repeats the write — the
  reason `link` is sent with response).
- The bridge keeps its own list on top of that: it only listens to a device
  that is paired and became paired while pairing was open (or was already
  paired when the bridge started).
- The bridge has no screen and no keys, so the pairing method is "Just Works":
  encrypted and bound to this phone, but with no code to compare. Whoever is
  in range **while pairing is open** can pair. So pairing is open only
  - while no device is paired at all,
  - for 3 minutes after the bridge box is switched on,
  - for 3 minutes after a paired phone sends `{"op":"pairing"}` (Setup →
    "Pair another device"), or after `bridge.sh pair` on the box.
- Phone side: INFO present and the device not bonded → the shell reads INFO,
  disconnects and reports `unpaired` (or `locked` when `open` is 0). The
  page shows a Pair button; `PodBridge.pair()` reconnects and calls Android's
  `createBond()`, which asks the user to confirm. No INFO characteristic (the
  macOS bridge) → no pairing, as before.
- One connection at a time: a device that connects without pairing is
  disconnected after 20 s (90 s while pairing is open).
- On the box: `bridge.sh paired`, `bridge.sh unpair ADDRESS`.

## Framing

Both directions use the same two layers.

**Message** = `[flags u8][length u24 little-endian][payload]`

- payload: one JSON object, UTF-8;
- `flags` bit 0 set: the payload is zlib-compressed (RFC 1950, what
  `java.util.zip.Inflater` reads by default). The bridge compresses payloads of
  160 bytes or more when that makes them smaller; the phone may send everything
  uncompressed.

**Chunk** = `[header u8][message bytes…]`, one chunk per ATT write / notification

- header bit 7: this chunk starts a message;
- header bits 0–6: running chunk counter, +1 per chunk (mod 128), per direction;
- chunk size ≤ the connection's ATT payload (MTU − 3); a message never shares a
  chunk with another message.

Receiver: if the counter is not the expected one, chunks were lost — drop the
partial message and wait for the next start chunk. Because state messages are
full snapshots, the next one repairs everything; the phone can also ask with
`{"op":"sync"}`.

Sizes with the real unit: name table 7.1 KB → 2.5 KB compressed, state 5.4 KB →
1.5 KB compressed (about 8 notifications at 185 bytes).

## Phone → bridge

Every message is a JSON object with `op`. Add `"rid": <number>` to get a reply;
without it only failures are reported. (`id` is not used for this because
commands use `id` for the parameter id.)

| op | Fields | Meaning |
|---|---|---|
| `link` | `mtu` (the connection's ATT MTU) | sent by the phone shell itself, right after subscribing and before the page's `hello`. A BlueZ bridge cannot see the MTU and uses 20-byte chunks until it is told; the macOS bridge ignores it. No reply. (app ≥ 0.1.32) |
| `hello` | `v` (the app's protocol version) | start: the bridge sends `names` then `state` |
| `pairing` | | let one more device pair for the next 3 minutes; reply carries `seconds`. Refused by a bridge without pairing |
| `sync` | | resend `names` and `state` |
| `select` | `preset`, optional `setlist` | load a preset |
| `enable` | `slot`, `on` | block on/off |
| `param` | `slot`, `id`, `value`, optional `float` (default true), `field` (`value`/`heel`/`toe`) | set a block parameter or its pedal range |
| `controller` | `slot`, `id`, `controller` (0, 1, 2) | assign an expression pedal |
| `model` | `slot`, `model` | load a model (empty model id removes the block) |
| `sys` | `id`, `value` | system parameter: mixer, mic, cab, inputs |
| `tempo` | `bpm` | tempo |
| `tempo_sync` | `slot`, `note` | tempo-sync note |
| `move` | `fx` (1–8), `zone`, `index` | move an FX block |
| `amp_position` | `position` (`pre`/`paths`/`post`) | where amp A sits |
| `footswitch` | `slot`, `fs` (0–9) | footswitch assignment |
| `rename` | `name` | preset name (edit buffer) |
| `reload` | | discard edits (reselect the preset) |
| `refresh` | | re-read the edit buffer from the POD |
| `backup` | | read all 512 presets to `backups/` on the bridge. The first one ever made there becomes the safety backup (`backups/original`, read-only, never written again) |
| `store` | optional `setlist`, `preset` (default: the current slot), `name` | save what the POD plays now as a stored preset. The bridge keeps what the slot held (`backups/replaced/`), writes, reads the slot back and only then answers; the reply carries `setlist`, `preset`, `name`. Saved to another slot, the POD then switches to it. Refused without a safety backup, while a task runs, or on a bridge started with `--no-store` (protocol ≥ 2.1) |
| `restore` | `backup` (an id from `backups`, default `original`), `scope` (`preset` / `setlist` / `all`), optional `setlist`, `preset` | write presets from a backup back to the POD; runs as a `task`, the outcome arrives in `message`. Presets that match already are not written. If the current slot is among them the POD loads it again (2.1) |
| `tone_save` | optional `name` | keep a copy of what the POD plays now in "My tones" on the bridge; reply carries `id`, `name`. Nothing on the POD changes (2.1) |
| `tone_load` | `id` | put one of "My tones" into the edit buffer (the stored preset is not touched) (2.1) |
| `tone_delete` | `id` | remove it from "My tones" (2.1) |

Slots, parameter ids, model ids, zones: `devices/hd500/README.md` and `ui/catalog.json`.

## Bridge → phone

| t | Fields | When |
|---|---|---|
| `names` | `setlists` [8], `names` [8][64] | after `hello`/`sync`, and when a name changes |
| `state` | `pod` (`on`; `starting` = on USB but not answering yet, as after switching it on; `off` = not on the bridge's USB) and `ready` (= `pod` is `on`). The bridge and the link stay up without the POD: it then sends only this, the rest of the state is empty, and commands are refused (2.2), `mode` (`usb`/`demo`), `setlist`, `preset`, `dirty`, `patch` (decoded preset: fx, amps, mixer, inputs, tempo), `layout` (FX numbers per zone), `pedals`, `task`, `message`, `message_n` (counts messages, so the same text twice is still new), `error`, `allow_store`, `backups` ([{`id`, `when` unix time, `original`}], the safety backup first), `tones` ([{`id`, `name`, `saved`}], newest first), `version` (a counter of states, nothing to do with software versions), `bridge_version`, `ui_version` (the web UI this bridge serves), `protocol` | after `hello`/`sync` and on every change, whether it came from the phone or from the pedalboard; at most one every 80 ms, older unsent ones are replaced |
| `reply` | `rid`, `ok`, optional `error`, `link`, and whatever the command returns (`store`, `tone_save`, `pairing`) | answer to a message that carried `rid`, or any failure |

Inside the phone app the shell adds one local message of its own for the UI:
`{"t":"link","state":"scanning|connecting|connected|disconnected|off|denied|unpaired|locked|pairing|released"}`.
`released`: the user tapped Disconnect; the app closes the link and does not search until Connect (`PodBridge.disconnect()` / `.connect()`). Nothing is sent to the bridge for this, it just sees the device go.
The page can call `PodBridge.pair()` and `PodBridge.enableBluetooth()` (Android's "turn on Bluetooth?" question).

## What has been checked

- Framing: 300 random messages at chunk sizes 20–512, a 177 KB message, and
  recovery after a dropped chunk (`bridge/ble/link.py --selftest`).
- Bridge logic over a loopback in place of the radio, against the simulator:
  hello → names + state, command → reply + new state, a device-side footswitch
  press reaching the phone side, refused and unknown commands.
- The UI on this transport: the click-through test (77 steps since journal 14) passes with a
  stand-in for the phone shell (`tools/apptest.sh`, "native transport").
- Radio: the Mac advertises the service (`bridge/ble/link.py --advertise`).
- A real phone (Pixel 6, Android 16, app from `android/`): connects at MTU 517
  (512-byte chunks); on/off and a slider drag on the phone changed the POD
  (readback), and a change made on the bridge side appeared on the phone.
- By hand (the user, same day): knob turns and footswitch presses on the POD
  show up in the phone app; control from the phone works.
- Pairing (Jetson bridge, Pixel 6, journal 21): pair from the app, control over
  the encrypted link, reconnect after a restart of bluetoothd and the bridge
  and after a power cycle, "not open for pairing" and the three ways to open
  it, and an unpaired device (the Mac, `tools/bletest.py`) getting nothing.
- **Not yet**: latency and range measurements; link loss in the middle of a gesture;
  a second phone or an iPhone; what the phone does when the bridge has forgotten it.

## Limits of this phase

- macOS bridge (development): no pairing/encryption — anything in Bluetooth
  range that knows the UUIDs can send commands; several phones may connect.
  `store` stays off by default on every bridge.
- Linux bridge: pairing as above. What it does not give: protection against
  someone pairing during an open window, or a check of *who* is on an
  encrypted link beyond BlueZ's own "paired" (5.48 does not report the link's
  encryption to the application). A paired device that connects without
  encrypting can subscribe and would see state updates, but cannot write.
- macOS bridge: CoreBluetooth through pyobjc 9.2 in `.venv` (newer pyobjc has
  no build for Python 3.8). Linux bridge: BlueZ 5.48 over D-Bus; one phone at
  a time, no send feedback (paced instead), advertising every 1.28 s
  (journal 18).
