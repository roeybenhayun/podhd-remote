#!/bin/sh
# Runs on the bridge box (Linux), from the directory deploy.sh fills:
#   ./bridge.sh start | stop | status | log      the bridge: POD on USB, web UI on the network, Bluetooth for the phone app
#   ./bridge.sh start --demo                     by hand only (no service): simulated POD
# With the service installed (podhd500-bridge.service, started at power-on) these go through systemd.
#   ./bridge.sh pair                             let one more phone pair over Bluetooth for the next 3 minutes
#   ./bridge.sh paired                           the paired phones;  ./bridge.sh unpair ADDRESS  removes one
#   ./bridge.sh bt-setup                         (root) wait for the Bluetooth adapter, load the dongle firmware
#   ./bridge.sh run [server options]             the server in the foreground - what the service runs
cd "$(dirname "$0")" || exit 1
UNIT=podhd500-bridge
PIDF=bridge.pid
LOG=bridge.log
service() { systemctl is-enabled "$UNIT" > /dev/null 2>&1; }
running() { [ -f "$PIDF" ] && kill -0 "$(cat "$PIDF")" 2>/dev/null; }
bt_setup() {        # needs root
    i=0
    while [ ! -e /sys/class/bluetooth/hci0 ] && [ $i -lt 20 ]; do sleep 1; i=$((i + 1)); done
    [ -e /sys/class/bluetooth/hci0 ] || { echo "no Bluetooth adapter"; return 0; }
    # A phone still linked to a bridge that has stopped would look connected and get nothing: drop it, it will search again.
    for h in $(hcitool con | sed -nE 's/.*handle ([0-9]+).*/\1/p'); do hcitool ledc "$h" 2> /dev/null; done
    # An RTL8761B dongle (ASUS USB-BT500) needs its firmware patch after every power-up; kernel 4.9 cannot load it.
    python3 rtl8761b_fw.py hci0 --dir firmware
    hciconfig hci0 up
}
opts() { if [ -e /sys/class/bluetooth/hci0 ]; then echo "--lan --ble"; else echo "--lan"; fi; }
case "$1" in
bt-setup)
    bt_setup
    ;;
run)
    shift
    PYTHONPATH=vendor exec python3 -u bridge/server.py $(opts) "$@"
    ;;
start)
    shift
    if service && [ $# -eq 0 ]; then
        sudo -n systemctl start "$UNIT" && sleep 4 && systemctl --no-pager -n 6 status "$UNIT" | sed -n '1,3p;/^$/,$p'
        exit
    fi
    if service && systemctl is-active "$UNIT" > /dev/null; then echo "the service is running: sudo systemctl stop $UNIT first"; exit 1; fi
    if running; then echo "already running (pid $(cat "$PIDF"))"; exit 0; fi
    sudo -n ./bridge.sh bt-setup
    CMD="PYTHONPATH=vendor setsid nohup python3 -u bridge/server.py $(opts) $* > $LOG 2>&1 < /dev/null & echo \$! > $PIDF"
    if id -nG | grep -qw bluetooth || ! getent group bluetooth | grep -qw "$(id -un)"; then
        sh -c "$CMD"
    else
        sg bluetooth -c "$CMD"          # added to the group after this login
    fi
    sleep 4
    if running; then cat "$LOG"; else echo "did not start:"; cat "$LOG"; rm -f "$PIDF"; exit 1; fi
    ;;
stop)
    if running; then kill "$(cat "$PIDF")"; echo stopped; rm -f "$PIDF"
    elif service; then sudo -n systemctl stop "$UNIT" && echo "service stopped (it starts again at the next power-on)"
    else echo "not running"; fi
    ;;
status)
    if running; then echo "running by hand (pid $(cat "$PIDF"))"
    elif service; then echo "service: $(systemctl is-active "$UNIT")"
    else echo stopped; fi
    ;;
log)
    if running || ! service; then tail -n 40 "$LOG"; else journalctl -u "$UNIT" --no-pager -n 40 -o cat; fi
    ;;
pair)
    touch pair-now && echo "pairing is open for 3 minutes (the bridge notices within 5 seconds)"
    ;;
paired)
    echo paired-devices | bluetoothctl 2> /dev/null | grep '^Device' || echo "no paired devices"
    ;;
unpair)
    [ -n "$2" ] || { echo "usage: $0 unpair ADDRESS   (see: $0 paired)"; exit 2; }
    echo "remove $2" | bluetoothctl 2> /dev/null | grep -E 'removed|not available' || echo "asked bluetoothd to remove $2"
    ;;
*)
    echo "usage: $0 start [server options] | stop | status | log | pair | paired | unpair ADDRESS"; exit 2
    ;;
esac
