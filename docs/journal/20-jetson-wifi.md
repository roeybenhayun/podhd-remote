# 20 — Wi-Fi on the Jetson for SSH

Date: 2026-11-20. Request: "configure the wireless dongle to connect to the
home network since I would like to ssh via the wireless connection". The user typed the password on the Jetson
(`sudo nmcli --ask dev wifi connect NETWORK`); it was not given to me.

## 1. Password accepted, no address

- After the user's command (run three times → three profiles), `wlan0` stayed
  in "connecting (getting IP configuration)".
- Logs: association and the WPA2 4-way handshake complete ("Key negotiation
  completed"), then DHCP requests go out and nothing comes back; after 45 s
  NetworkManager gives up and starts over. So not the password.
- Wi-Fi power saving was already off. Setting it off again and reconnecting:
  same failure.

## 2. Cause and fix: the driver

- The dongle (Edimax EW-7811Un, RTL8188CUS, `7392:7811`) was bound to the
  kernel's `rtl8192cu` driver. `rtl8xxxu`, also in this kernel, lists the
  same device.
- Unloaded `rtl8192cu`, bound the dongle to `rtl8xxxu` by hand
  (`/sys/bus/usb/drivers/rtl8xxxu/bind`): connected at once, address
  JETSON-WIFI-ADDRESS, ping to the router 3 / 3.
- Made permanent: `/etc/modprobe.d/blacklist-rtl8192cu.conf`
  (`blacklist rtl8192cu`).
- Profiles: the two duplicates deleted;
  the home network has autoconnect priority 10, above the two older saved
  networks (left in place).

## 3. Checks

- With the wired interface switched off for a moment (`nmcli dev disconnect
  eth0`, then connected again): SSH from the Mac to JETSON-WIFI-ADDRESS works and
  the web UI answers there (HTTP 200).
- After a restart of the Jetson (17:09 on its clock, clean shutdown record):
  `rtl8192cu` not loaded, `wlan0` on `rtl8xxxu` connected to the home network
  by itself with the same address, SSH over Wi-Fi works; the bridge service
  was up 11 s after kernel start and the phone reconnected (512-byte packets).
- Link quality seen: −56 to −67 dBm; transmit rate reported 1–7 Mbit/s. Fine
  for SSH and the UI, slow for copying large files.
- Ethernet cable unplugged by the user: SSH to JETSON-WIFI-ADDRESS and to
  `JETSON.local` works, `eth0` "unavailable", default route and
  internet through Wi-Fi, web UI HTTP 200, bridge active, phone still on
  Bluetooth. Signal there −72 dBm, 1 Mbit/s reported.
- Not checked: how stable `rtl8xxxu` is over hours.

## 4. How to reach the Jetson now

    ssh USER@JETSON.local       # by name, whatever the address
    ssh USER@JETSON-WIFI-ADDRESS          # Wi-Fi (address from the router, can change)
    ssh USER@JETSON-ETHERNET-ADDRESS           # Ethernet, while the cable is in
    ssh USER@192.168.55.1             # USB cable to the Mac (only while it is plugged in)

The user is removing the USB cable to the Mac: from here on the Jetson is
reached over Wi-Fi, and code is deployed with
`tools/bridge/deploy.sh USER@JETSON.local`. If Wi-Fi ever fails, the
USB cable (or Ethernet) is the way back in.
