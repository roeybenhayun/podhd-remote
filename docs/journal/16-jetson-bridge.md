# 16 — The bridge on a small Linux box (Jetson), step 1: USB + network

Date: 2026-11-19. Request: the laptop should not have to sit next to the POD.
The user has a Jetson Xavier NX and proposed it as the bridge, with a Bluetooth
dongle for the phone. Agreed order: (1) USB side on the Jetson, UI over the
home network in a browser; (2) Bluetooth backend for Linux; (3) pairing, start
on boot. This entry is step 1. "Do not change the JetPack version" (user).

## 1. Options looked at before starting

- A Bluetooth dongle straight into the POD's USB-B port: does not exist for
  this. The POD is the USB *device*; something must be the host and speak the
  Line 6 protocol. USB-host Bluetooth-MIDI adapters only handle class-compliant
  USB-MIDI. Not verified by buying one.
- Bluetooth-MIDI adapter on the 5-pin MIDI jacks: no bridge needed, but only
  what the HD500 exposes over MIDI (preset change, footswitches, pedals, tap,
  looper — from memory, not checked against the Line 6 MIDI reference). No
  editing. Not pursued.
- Phone as USB host (cable), ESP32-S3: noted, not pursued.
- Small Linux box running the existing bridge: chosen. Jetson now because it
  is on hand; a Pi Zero 2 W class board would run the same code later.
- Wi-Fi or Bluetooth at a gig: Bluetooth (no network to set up, reconnects by
  itself); Wi-Fi/Ethernet for bring-up and maintenance. The user's Wi-Fi dongle
  (Edimax EW-7811Un, RTL8188CUS) is a poor access point on Linux.

## 2. The box

Read over SSH (USB cable to the Mac: the Jetson appears at 192.168.55.1; the
Mac's key was already installed).

| | |
|---|---|
| Hardware | Xavier NX module on a Jetson Nano carrier board (5 V barrel jack; M.2 slot empty) |
| System | JetPack 4.4 (L4T R32.4.3), Ubuntu 18.04.4, kernel 4.9.140-tegra, aarch64 |
| Python | 3.6.9; no pip, no pyusb; `dbus` and `gi` bindings present |
| USB | libusb-1.0 present; **no Line 6 driver** in the kernel (`CONFIG_SND_USB_PODHD` not set) |
| Bluetooth | BlueZ 5.48; `btusb`, `btbcm`, `btrtl`, `btintel` modules present; no adapter. `CONFIG_BT_LE` is "not set" — effect on LE not established, to be settled with a dongle |
| Network | eth0 on the home network (JETSON-ETHERNET-ADDRESS by DHCP), internet reachable; Wi-Fi dongle not associated |
| Storage | 14 GB eMMC, 2.4 GB free |
| Access | `sudo` without a password |

## 3. What had to change

- `app/server.py`: `ThreadingHTTPServer` only exists from Python 3.7; fall back
  to `ThreadingMixIn + HTTPServer`. Everything else parsed and ran on 3.6.
- `tools/podhd.py`: `libusb_package` (the libusb wheel the Mac uses) is
  optional; without it pyusb finds the system libusb. On Linux, detach a kernel
  driver from interface 1 if one is bound (none on this kernel; untested path).
- `tools/bridge/deploy.sh USER@HOST`: copies `app/`, `tools/podhd.py`,
  `tools/patch.py`, `presets/` to `~/podhd500/` (same layout as the repo),
  pyusb 1.2.1 from `.venv` to `~/podhd500/vendor/` (pure Python, so nothing is
  installed with apt or pip), and installs
  `/etc/udev/rules.d/50-podhd500.rules` (POD `0e41:414d` → group `audio`,
  mode 0660) so the bridge does not run as root.
- `tools/bridge/bridge.sh start [--demo] | stop | status | log` on the box:
  runs `app/server.py --lan` in the background, log in `~/podhd500/bridge.log`.
  Not started on boot yet (step 3).

## 4. Checks without the POD

- Demo mode on the Jetson (Python 3.6): state served over the home network.
- `tools/apptest.sh http://JETSON-ETHERNET-ADDRESS:8765` from the Mac: 77 / 77 on both
  transports — the UI and `device.Hub` behave the same on 3.6.
- pyusb 1.2.1 on the Jetson loads the libusb backend and lists the USB devices.
- Mac, changed `podhd.py`, real POD: `tools/podhd.py info` still reads the
  current preset (read only).

## 5. With the POD on the Jetson

The Mac's bridge was stopped and the user moved the POD's USB cable to the
Jetson (through the carrier board's hub, high speed). A waiting loop on the
Jetson started the bridge when the POD appeared.

- Enumeration: `0e41:414d`, both interfaces "Vendor Specific", no kernel driver
  bound (interface 1 then shows `usbfs` = our bridge). The device node came up
  as `root:audio 0664`, so the udev rule applied; no root, no detach step.
- `bridge.sh start` → "POD HD500 app (usb)"; state over the home network shows
  the unit's current preset (set list 0, 03D "Uber Wet") with its blocks.
- Control, each read back from the POD with `refresh` and then restored:
  Tube Drive off → reads off, on → reads on; DRIVE 0.42 → 0.25 → reads 0.25,
  back to 0.42 → reads 0.42.
- Timing of `POST /api/cmd` from the Mac over the home network (the Mac on
  Wi-Fi, the Jetson wired): 20 parameter commands, median 39 ms, max 58 ms.
  Bridge process: ~0 % CPU idle, 0.3 % of memory. No errors in the log.
- The phone (on the home Wi-Fi) reaches the Jetson's address (ping).
- Phone browser: `https://` gives "SSL protocol error" (the bridge speaks plain
  HTTP only; reproduced with curl). With `http://` typed out the UI loads on
  the Pixel and shows the unit's preset.
- By hand (the user, same day, phone browser): wah and amp on/off "seems to be
  working". Whether that included presses on the POD itself showing up in the
  page was not said.
- **Not checked** by me: POD → bridge events on Linux (footswitch, knob, pedal,
  tap — nobody pressed anything during the check); the UI in the phone's
  browser against the real unit; long runs; the POD being switched off and on
  while the bridge runs (the bridge does not reconnect by itself).

## 6. How to use it now

    tools/bridge/deploy.sh USER@192.168.55.1      # from the Mac, after changing the code
    ssh USER@192.168.55.1 '~/podhd500/bridge.sh start'    # also: stop | status | log
    http://JETSON-ETHERNET-ADDRESS:8765/                     # UI, any browser on the home network

The address is given by the router (DHCP) and can change. The Android app
still talks only Bluetooth, so until step 2 the phone uses its browser.

## 7. Open

- Step 2: Bluetooth backend for BlueZ 5.48 (same service and framing as
  `app/ble.py`), needs a dongle — Broadcom BCM20702 or CSR8510 class; newer
  Realtek Bluetooth 5 dongles are unlikely to work on kernel 4.9. First test:
  does this kernel advertise and accept an LE connection at all (`CONFIG_BT_LE`).
- Step 3: pairing; start on boot (systemd); reconnect when the POD is power-
  cycled; a fixed address or name; change the login.
- The Mac bridge is stopped; to go back, plug the POD into the Mac, unload the
  Line 6 driver again (journal 06) and start `app/server.py --ble`.
