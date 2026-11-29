# 27 — One light for the link, one for the POD

Date: 2026-11-21. Asked for: a separate indicator for the POD — "BT can still
be connected while the POD is turned off, right? So 'Connected' is for both
the BT and the POD; let's separate this."

## It was not true yet

Until now the answer to "BT can stay connected while the POD is off" was no:
the bridge program stopped when the POD went away (journal 19: exit, systemd
starts it again, it stops again because there is no POD — every 4 s). No
program, no Bluetooth: the app showed "Disconnected" and searched. So the one
"Connected" light really did stand for both, because both went down together.

Second thing found the same day (journal 26): after a power cycle the bridge
came back before the POD answered and served an empty preset.

## Bridge: stays up without the POD

- `server.py` no longer needs the POD at start and no longer exits when it
  goes. The Hub gets a function that opens the device (`open_dev`) instead of
  the device.
- Hub worker, one of four things per turn: the device has gone → close it,
  forget queued work, `pod = off`; no device → try to open it once a second;
  device there but not read yet → drain what it sent, try the start-up read
  (`pod = starting`), again a second later if it does not answer; otherwise
  serve as before (`pod = on`).
- State: `pod` = `on` / `starting` / `off`, `ready` = `pod` is `on`. Commands
  are refused with a sentence saying which it is. Protocol 2.2.
- Log lines: `POD HD500: not there (…) - waiting for it`, `on USB`,
  `answering`, `gone`.
- The service keeps `Restart=always`, now only for the unexpected.

Checked with a stand-in device that can be "unplugged", is silent for 2 s
after it appears and sends its own messages meanwhile: off → refused → on →
starting → on → commands work → gone (closed) → off → on again.

## UI

- Header: two lights instead of one. **Link** — "BT" in the app, "Bridge" in a
  browser, green; while it is down the words say why as before (Searching…,
  Not paired, Disconnected, …), red. **POD** — green "POD"; amber "POD
  starting"; red "POD off"; grey while the link is down (nothing is known
  then); amber "Demo" with the simulator.
- POD off or starting: the last preset stays on screen, Save / Revert go
  away, and the line under the header says which of the two is missing
  ("PODHD Link is connected · the POD HD500 is switched off, or not plugged
  into it"). Setup → Bluetooth keeps saying "Connected to PODHD Link", with
  Disconnect and Pair another device usable.

`tools/apptest.sh`: 112 / 127 / 16 pass (five new checks: POD off, starting,
back, with the link staying up).

On the real hardware (user, tablet with app 0.2.21 connected): POD switched
off and on — "it works". The bridge's log for it: `gone`, `not there - waiting
for it`, `on USB`, `answering`, with no Bluetooth disconnect and no restart of
the bridge in between; afterwards User 4 / 01A "Testing", nothing unsaved. Colours alone do not carry it: every state also has its
words.
