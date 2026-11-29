#!/bin/sh
# Copy the bridge to a Linux box and prepare it:   bridge/boards/linux/deploy.sh USER@HOST
#   ~/podhd500/bridge, devices, ui                             the bridge itself (same layout as this repo)
#   ~/podhd500/bridge.sh                                       start, stop, status, log, pairing (what the service runs)
#   ~/podhd500/vendor/usb                                      pyusb (pure Python), taken from .venv
#   ~/podhd500/rtl8761b_fw.py, firmware/                       firmware loader for RTL8761B Bluetooth dongles (journal 18);
#                                                              only used when such a dongle is plugged in (boards/jetson)
#   /etc/udev/rules.d/50-podhd500.rules                        USB access for the bridge user (needs sudo there)
#   group "bluetooth"                                          the bridge user is added to it (to talk to bluetoothd)
#   /etc/systemd/system/podhd500-bridge.service                starts the bridge at power-on; (re)started by this script
# On the box:  ~/podhd500/bridge.sh status | log | stop | start     (journals 16, 18, 19)
set -e
HOST=${1:?usage: bridge/boards/linux/deploy.sh USER@HOST}
cd "$(dirname "$0")/../../.."
PYUSB=$(ls -d .venv/lib/python3*/site-packages/usb | head -1)
[ -d "$PYUSB" ] || { echo "pyusb not found in .venv"; exit 1; }
SSH="ssh -o BatchMode=yes"
FW=bridge/boards/jetson/firmware                 # Realtek's files from linux-firmware (rtl_bt/), not kept in git
for f in rtl8761bu_fw.bin rtl8761bu_config.bin; do
    [ -s "$FW/$f" ] || { mkdir -p "$FW"; curl -fsSL -o "$FW/$f" "https://gitlab.com/kernel-firmware/linux-firmware/-/raw/main/rtl_bt/$f"; }
done

# app, tools, presets: the copies from before the directories were reorganised (0.2.N); nothing else lived in them.
# backups/ and tones/ on the box are the bridge's own data and are not touched.
$SSH "$HOST" 'mkdir -p ~/podhd500/vendor && rm -rf ~/podhd500/app ~/podhd500/tools ~/podhd500/presets'
rsync -a --delete --exclude __pycache__ --exclude boards -e "$SSH" bridge devices ui "$HOST:podhd500/"
rsync -a --delete --exclude __pycache__ -e "$SSH" "$PYUSB" "$HOST:podhd500/vendor/"
rsync -a -e "$SSH" bridge/boards/linux/bridge.sh bridge/boards/linux/50-podhd500.rules bridge/boards/linux/podhd500-bridge.service bridge/boards/jetson/rtl8761b_fw.py "$HOST:podhd500/"
rsync -a -e "$SSH" "$FW" "$HOST:podhd500/"
# Component versions, shown in the UI under Setup (tools/version.sh, bridge/versions.py)
$SSH "$HOST" "echo '{\"bridge\": \"$(tools/version.sh bridge)\", \"ui\": \"$(tools/version.sh app)\"}' > podhd500/VERSION"
$SSH "$HOST" 'chmod +x ~/podhd500/bridge.sh
if ! cmp -s ~/podhd500/50-podhd500.rules /etc/udev/rules.d/50-podhd500.rules; then
    sudo -n cp ~/podhd500/50-podhd500.rules /etc/udev/rules.d/ && sudo -n udevadm control --reload-rules \
        && sudo -n udevadm trigger --subsystem-match=usb --attr-match=idVendor=0e41 && echo "udev rule installed"
fi
if ! getent group bluetooth | grep -qw "$(id -un)"; then
    sudo -n usermod -aG bluetooth "$(id -un)" && sudo -n systemctl reload dbus && echo "added $(id -un) to group bluetooth"
fi
cd ~/podhd500
if [ -f bridge.pid ]; then ./bridge.sh stop; fi                       # a copy started by hand
sed -e "s|@USER@|$(id -un)|g" -e "s|@HOME@|$HOME|g" podhd500-bridge.service > /tmp/podhd500-bridge.service
if ! cmp -s /tmp/podhd500-bridge.service /etc/systemd/system/podhd500-bridge.service; then
    sudo -n cp /tmp/podhd500-bridge.service /etc/systemd/system/ && sudo -n systemctl daemon-reload && echo "service installed"
fi
sudo -n systemctl enable podhd500-bridge 2> /dev/null
sudo -n systemctl restart podhd500-bridge && echo "service restarted"
python3 --version; du -sh ~/podhd500 | cut -f1'
echo "deployed to $HOST:podhd500"
