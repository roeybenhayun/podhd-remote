# 18 — Bluetooth on the Jetson bridge (step 2)

Date: 2026-11-20. The user bought an ASUS USB-BT500 (Bluetooth 5.0, Realtek
RTL8761B) — the dongle I had advised against for this kernel — plugged it into
the Jetson and asked to "make this BT working". JetPack stays as it is.

## 1. The dongle on kernel 4.9

- Enumerates as `0b05:190e`, standard Bluetooth class, bound by `btusb` as a
  generic controller: `hci0` comes up, `btmgmt info` lists `le` and
  `advertising` as supported. So `CONFIG_BT_LE` "not set" (journal 16) does
  not stop LE on this kernel.
- Read Local Version: manufacturer 0x005d (Realtek), HCI revision 0x000b, LMP
  subversion 0x8761 = RTL8761B running its ROM. `btrtl` in 4.9 does not know
  the chip (journal 16), so no firmware patch is loaded.
- Symptom in that state: the first ~46 commands (the kernel's init) work,
  then, a few minutes later, commands go unanswered ("hci0 command 0x0c14 tx
  timeout", answers arriving one command late). `hciconfig down` / `up`
  brings it back for a while. USB autosuspend was ruled out (`power/control`
  is `on`).

## 2. Paths considered for the firmware

- Rebuild `btusb`/`btrtl` from a newer kernel for 4.9: years of API drift. No.
- Realtek's out-of-tree `rtk_btusb` driver: would need building a module from
  third-party source on the Jetson. Kept as a fallback, not needed.
- **Load the patch from user space** — chosen. `tools/bridge/rtl8761b_fw.py`
  does what `btrtl.c` does: vendor command fc6d (ROM version: 1), take the
  matching patch out of `rtl_bt/rtl8761bu_fw.bin` (linux-firmware; epatch
  format, patch for ROM version 1 = 30204 bytes), append
  `rtl8761bu_config.bin` (6 bytes), send in 252-byte pieces with vendor
  command fc20. It uses the HCI *user channel* (adapter down, root), so the
  kernel stack and bluetoothd are out of the way during the download.
  - Result: 30210 bytes in 0.2 s; the controller then reports HCI revision
    0xdfc6, LMP subversion 0xd922 (firmware version dfc6d922).
  - The patch is in RAM: gone after a power cycle of the dongle or a reboot.
    `bridge.sh start` runs the loader every time; it leaves an already
    patched adapter alone (checked with `hciconfig version`) and patches one
    that is in ROM state — both paths have run (the second after the reboot
    in §5).
  - A first version always took the adapter down first and once failed with a
    timeout on its first command; now it skips patched adapters and retries
    that command.
- The firmware files are not in git: `deploy.sh` downloads them to
  `tools/bridge/firmware/` (gitlab.com/kernel-firmware/linux-firmware).

## 3. GATT server on BlueZ 5.48 — `app/ble_bluez.py`

- bluetoothd on the Jetson offers `GattManager1` and `LEAdvertisingManager1`
  without the experimental flag. The backend registers the same service, RX
  and TX characteristics and advertisement as the Mac one, with `dbus-python`
  and GLib (both already installed); `ble.make_peripheral()` picks the
  backend by operating system.
- D-Bus access: the bridge user has to be in group `bluetooth`, and
  `dbus-daemon` only notices a new membership after `systemctl reload dbus`
  (first attempt: AccessDenied although `id` showed the group).
- What 5.48 does not tell a GATT server, and what was done about it:
  - **The ATT MTU.** Notifications longer than MTU − 3 are cut off silently.
    New link message from the phone shell right after subscribing:
    `{"op":"link","mtu":N}` (app 0.1.32). Without it (older app) the bridge
    waits 1 s and uses 20-byte chunks. BlueZ ≥ 5.50 passes `mtu` with writes;
    that is used when present (not seen here).
  - Which phone subscribed (`StartNotify` has no sender): one subscriber is
    assumed. No "notification sent" feedback: sending is paced (40 kB/s cap).
  - A phone BlueZ has not seen before appears as a new object, not as a
    property change — both are watched for the connect / disconnect log.
- Advertising interval: the kernel default (1.28 s) stays. The debugfs knobs
  to change it do not exist here (`CONFIG_BT_DEBUGFS` not set).

## 4. Result with the phone

Pixel 6 with app 0.1.31 (the previous build, no MTU message), not on USB
during these tests — everything below is seen from the Jetson:

- Connected by itself as soon as the bridge advertised. Recorded with btmon:
  LE connection from a resolvable address, MTU exchange 517 / 517, data
  length 251, connection interval 20 ms (after a short spell at 70 ms), a
  write command of 27 bytes (the app's `hello`).
- State flows to the phone: 6 forced refreshes → 608 data packets (20-byte
  chunks), all sent within the 6 s, none queued afterwards.
- Dropping the link from the Jetson (`hcitool ledc`), twice: the phone was
  back 4 s later each time; the log shows disconnect, unsubscribe, connect,
  subscribe.
- `app/ble.py --selftest` on the Mac (framing + bridge loopback, now with
  the link message): all pass.
- **Not checked**: what the phone's screen shows (no adb, nobody reported
  yet); a command from the phone reaching the POD over this link (only the
  `hello` write was seen); app 0.1.32 with full-size packets (built, not
  installed — the phone was not attached); range; long runs.
- `tools/bletest.py` (the Mac acting as the phone, for measuring the link)
  has **not** connected yet: in both attempts the phone took the bridge's
  single connection first. Untested tool.

## 5. An unexplained restart of the Jetson

During these tests the Jetson restarted once (previous session 16:26–16:44 on
its clock, no shutdown record, journal not persistent, nothing in pstore). It
happened while the bridge was advertising and the phone was probably
connecting for the first time; it has not happened again in the reconnect and
refresh tests after it. Cause, from the user afterwards: the power cable came
out when the Jetson was moved. Not a crash (journal 19).

## 6. How to use it now

    tools/bridge/deploy.sh USER@192.168.55.1
    ssh USER@192.168.55.1 '~/podhd500/bridge.sh start'   # loads the dongle firmware, starts USB + HTTP + Bluetooth

The phone app then finds "POD HD500" by itself. One phone at a time.

## 7. Open

- Start on boot (after a reboot nothing runs and the dongle is unpatched
  until `bridge.sh start`), reconnect to the POD after it was switched off,
  pairing, default login — step 3.
- Install 0.1.32 on the phone and compare the load time of a preset with
  20-byte and full-size packets.
- Find out whether the restart in §5 repeats.
