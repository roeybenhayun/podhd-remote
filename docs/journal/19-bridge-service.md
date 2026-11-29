# 19 — The bridge starts by itself; phone app 0.1.33 on the Jetson link

Date: 2026-11-20. Requests: install the new build on the phone; "have a
service that starts the bridge after power on"; Wi-Fi for SSH (§5).
Also from the user: the restart of journal 18 §5 was the power cable coming
out when the Jetson was moved — not a crash. That question is closed.

## 1. Service

- `tools/bridge/podhd500-bridge.service` → `/etc/systemd/system/` (installed,
  enabled and restarted by `deploy.sh`; user and home directory filled in).
  - `ExecStartPre` (as root): `bridge.sh bt-setup` — wait up to 20 s for
    `hci0`, drop leftover phone links, load the dongle firmware, adapter up.
  - `ExecStart` (as the bridge user): `bridge.sh run` — the server in the
    foreground, `--lan`, plus `--ble` when there is an adapter.
  - `Restart=always`, 4 s.
- `bridge.sh start | stop | status | log` now go through systemd when the
  service is installed (`start --demo` still runs a copy by hand).

## 2. What had to change for unattended running

- **POD switched off / unplugged.** The reader thread used to log errors for
  ever. Now `podhd.PodHD` calls `on_lost` on "no such device" and the server
  exits; the service starts it again every 4 s until the POD is back.
  Simulated by de-authorising the POD's USB device on the Jetson and
  authorising it again: the service went to "activating" and was serving the
  POD's preset again a few seconds after it returned. Not tried with the
  POD's real power switch.
- **Phone still linked to a bridge that has gone.** The radio link belongs to
  bluetoothd, so it survives the bridge process; the phone then looks
  connected and gets nothing, and the adapter refuses to advertise
  ("Failed to register advertisement") while it holds that link. Now:
  `bt-setup` drops LE links before every start, the bridge drops any it
  still finds, and advertising is retried every 3 s. Seen working: phone
  back and subscribed 3–4 s after a restart.
- **Bluetooth not there yet at start.** `ble_bluez` waits for an adapter
  instead of giving up.
- **Firmware loader at boot.** First boot test: `rtl8761b_fw: timed out` —
  the service started, but the dongle stayed in ROM state (revision 0xb).
  Run by hand a minute later the loader worked, so it was the moment: at
  boot the kernel and bluetoothd (AutoEnable) are still bringing the adapter
  up when the loader takes it away. Now the loader waits until the adapter
  is "UP RUNNING" plus 1 s, and retries the whole procedure up to 4 times.
  Why the controller answers nothing in that situation: not established.
  Running the loader by hand while the service is up removes and re-adds the
  adapter under the bridge (its registrations are lost) — restart the
  service after that.

## 3. Boot test (second one, after the fixes)

`sudo reboot`, nothing touched afterwards; times since kernel start:

    4.8 s   service starting
    10.3 s  dongle firmware loaded (30210 bytes, 0.2 s)
    11.3 s  bridge serving the POD (USB) on :8765
    11.4 s  advertising
    14.0 s  phone connected      15.3 s  phone subscribed

SSH answered 28 s after the reboot command. One run; a cold power-on (the
user's real case) has not been timed.

## 4. Phone app 0.1.33 over the Jetson link

- Installed over USB; the app connected by itself. Phone log: MTU 517,
  connection interval settling at 15 ms. Bridge log: "512 bytes per packet"
  — the new `link` message arrived (journal 18 §3).
- Screenshot: 02A "Jimi Got Gyped" with the POD's values, green status dot.
- Control: tapping the amp's POWER switch in the app (adb tap) → the bridge
  reported amp A off; second tap → on; re-read from the POD at the end: on.
  First command from the phone to the POD through the Jetson that I have
  seen. Not measured: latency, range.

## 5. Wi-Fi for SSH — waiting for the password

- The dongle sees the home network (WPA2, channel 1, signal 70 %). The saved
  profiles on the Jetson are for other networks.
- The password is needed; the user types it on the Jetson
  (`sudo nmcli --ask dev wifi connect NETWORK`), then the profile gets
  priority over the old ones.
- avahi is running: `ssh USER@JETSON.local` works whatever address
  the router hands out.

## 6. Open

- Pairing; change the login.
- Cold power-on with the POD switched on later / earlier than the Jetson.
- Shutting down: the Jetson is simply unplugged at a gig; the root file
  system is mounted read-write. Not addressed.
