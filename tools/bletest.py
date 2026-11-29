#!/usr/bin/env python3
"""Act as the phone: connect to a bridge over Bluetooth LE from this Mac and exercise the link.

  .venv/bin/python tools/bletest.py [--seconds N] [--toggle SLOT]

Scans for the bridge's service, connects, subscribes, sends the phone shell's "link" message and
"hello", and reports what comes back and how long it takes. With --toggle SLOT it also switches
that block off and on again (two commands with replies) - on a bridge with a real POD this changes
the sound for a moment. Uses CoreBluetooth (pyobjc, .venv); framing from bridge/ble/link.py.
Link specification: docs/link-protocol.md.
Against a bridge that wants pairing (the Jetson) this Mac is an unpaired device: it connects and
subscribes, gets nothing, and is disconnected after a while - which is the test (journal 21).
"""
import os
import sys
import threading
import time

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
from bridge.ble import link as ble          # noqa: E402

import objc                                   # noqa: E402
import CoreBluetooth as CB                    # noqa: E402
import dispatch                               # noqa: E402
from Foundation import NSObject, NSData       # noqa: E402

T0 = time.time()
inbox, ready, gone = [], threading.Event(), threading.Event()
got = threading.Condition()
state = {"per": None, "rx": None, "tx": None, "size": 20, "rssi": None, "name": None}
tx_chunker, rx_asm = ble.Chunker(), ble.Reassembler()


def log(text):
    print("%6.2f  %s" % (time.time() - T0, text), flush=True)


def uuid(s):
    return CB.CBUUID.UUIDWithString_(s)


class Central(NSObject, protocols=[objc.protocolNamed("CBCentralManagerDelegate"), objc.protocolNamed("CBPeripheralDelegate")]):
    def centralManagerDidUpdateState_(self, mgr):
        if mgr.state() != CB.CBManagerStatePoweredOn:
            return log("Bluetooth state %d (not on / not allowed)" % mgr.state())
        log("scanning for service %s" % ble.SERVICE_UUID)
        mgr.scanForPeripheralsWithServices_options_([uuid(ble.SERVICE_UUID)], None)

    def centralManager_didDiscoverPeripheral_advertisementData_RSSI_(self, mgr, per, adv, rssi):
        if state["per"] is not None:
            return
        state.update(per=per, rssi=int(rssi), name=adv.get(CB.CBAdvertisementDataLocalNameKey) or per.name())
        log("found '%s', RSSI %d dBm" % (state["name"], state["rssi"]))
        mgr.stopScan()
        mgr.connectPeripheral_options_(per, None)

    def centralManager_didConnectPeripheral_(self, mgr, per):
        log("connected")
        per.setDelegate_(self)
        per.discoverServices_([uuid(ble.SERVICE_UUID)])

    def centralManager_didFailToConnectPeripheral_error_(self, mgr, per, error):
        log("connect failed: %s" % error)
        gone.set()

    def centralManager_didDisconnectPeripheral_error_(self, mgr, per, error):
        log("disconnected%s" % (": %s" % error.localizedDescription() if error else ""))
        gone.set()

    def peripheral_didDiscoverServices_(self, per, error):
        for s in per.services() or []:
            per.discoverCharacteristics_forService_([uuid(ble.RX_UUID), uuid(ble.TX_UUID)], s)

    def peripheral_didDiscoverCharacteristicsForService_error_(self, per, service, error):
        for c in service.characteristics() or []:
            if c.UUID().isEqual_(uuid(ble.RX_UUID)):
                state["rx"] = c
            elif c.UUID().isEqual_(uuid(ble.TX_UUID)):
                state["tx"] = c
        if state["rx"] is None or state["tx"] is None:
            return log("service found, characteristics missing")
        per.setNotifyValue_forCharacteristic_(True, state["tx"])

    def peripheral_didUpdateNotificationStateForCharacteristic_error_(self, per, ch, error):
        if error is not None:
            return log("subscribe failed: %s" % error)
        state["size"] = int(per.maximumWriteValueLengthForType_(CB.CBCharacteristicWriteWithoutResponse))
        log("subscribed; %d bytes per packet (ATT MTU %d)" % (state["size"], state["size"] + 3))
        ready.set()

    def peripheral_didUpdateValueForCharacteristic_error_(self, per, ch, error):
        value = ch.value()
        for obj in rx_asm.feed(bytes(value) if value is not None else b""):
            with got:
                inbox.append((time.time(), obj))
                got.notify_all()


def send(obj):
    for chunk in tx_chunker.split(ble.pack(obj), min(state["size"], 512)):
        state["per"].writeValue_forCharacteristic_type_(NSData.dataWithBytes_length_(chunk, len(chunk)), state["rx"],
                                                        CB.CBCharacteristicWriteWithoutResponse)


def wait_for(pred, timeout=8.0):
    end = time.time() + timeout
    seen = 0
    with got:
        while True:
            for t, obj in inbox[seen:]:
                if pred(obj):
                    return t, obj
            seen = len(inbox)
            left = end - time.time()
            if left <= 0:
                return None, None
            got.wait(left)


def main():
    argv = sys.argv[1:]
    seconds = float(argv[argv.index("--seconds") + 1]) if "--seconds" in argv else 0
    toggle = int(argv[argv.index("--toggle") + 1]) if "--toggle" in argv else None
    delegate = Central.alloc().init()
    queue = dispatch.dispatch_queue_create(b"podhd500.bletest", None)
    mgr = CB.CBCentralManager.alloc().initWithDelegate_queue_options_(delegate, queue, None)
    if not ready.wait(30):
        log("no bridge found / not subscribed within 30 s")
        return 1
    t_ready = time.time()
    send({"op": "link", "mtu": state["size"] + 3})
    send({"op": "hello", "v": ble.LINK_VERSION, "rid": 1})
    t, names = wait_for(lambda m: m.get("t") == "names")
    if names is None:
        log("no preset names within 8 s (gaps seen: %d)" % rx_asm.gaps)
        return 1
    log("names: %d set lists, first '%s'  (%.0f ms after hello)" % (len(names["setlists"]), names["setlists"][0], (t - t_ready) * 1000))
    t, st = wait_for(lambda m: m.get("t") == "state")
    if st is None:
        log("no state within 8 s")
        return 1
    log("state: mode %s, set list %d preset %d '%s'  (%.0f ms after hello)" % (st["mode"], st["setlist"], st["preset"], st["patch"]["name"], (t - t_ready) * 1000))

    times = []
    for i in range(10):                                   # round trips: a command that changes nothing
        t0 = time.time()
        send({"op": "sync", "rid": 100 + i})
        t, r = wait_for(lambda m, rid=100 + i: m.get("t") == "reply" and m.get("rid") == rid, 5)
        if r is None:
            log("no reply to sync %d" % i)
            break
        times.append((t - t0) * 1000)
        time.sleep(0.15)
    if times:
        times.sort()
        log("command -> reply over Bluetooth: median %.0f ms, max %.0f ms (%d round trips)" % (times[len(times) // 2], times[-1], len(times)))

    if toggle is not None:
        fx = next((f for f in st["patch"]["fx"] if f["slot"] == toggle), None)
        if fx is None or fx.get("empty"):
            log("no block in slot %d" % toggle)
        else:
            for on in (not fx["enabled"], fx["enabled"]):
                t0 = time.time()
                send({"op": "enable", "slot": toggle, "on": on, "rid": 200 + on})
                t, r = wait_for(lambda m, rid=200 + on: m.get("t") == "reply" and m.get("rid") == rid, 5)
                ts, s2 = wait_for(lambda m: m.get("t") == "state" and next(f for f in m["patch"]["fx"] if f["slot"] == toggle)["enabled"] == on, 5)
                log("%s %s: reply %s, state shows it %s" % (fx["name"], "on" if on else "off", "ok after %.0f ms" % ((t - t0) * 1000) if r and r.get("ok") else r,
                                                          "after %.0f ms" % ((ts - t0) * 1000) if s2 else "NOT"))
                time.sleep(0.4)
    if seconds:
        log("listening for %.0f s (press something on the POD)" % seconds)
        n = len(inbox)
        end = time.time() + seconds
        while time.time() < end and not gone.is_set():
            time.sleep(0.2)
            for t, obj in inbox[n:]:
                if obj.get("t") == "state":
                    log("state from the bridge: preset %d '%s', dirty %s" % (obj["preset"], obj["patch"]["name"], obj["dirty"]))
            n = len(inbox)
    log("gaps in received chunks: %d; messages received: %d" % (rx_asm.gaps, len(inbox)))
    mgr.cancelPeripheralConnection_(state["per"])
    gone.wait(3)
    return 0


if __name__ == "__main__":
    sys.exit(main())
