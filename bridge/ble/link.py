#!/usr/bin/env python3
"""Bluetooth LE link of the bridge:  phone app  <-BLE->  this machine  <-USB->  POD HD500.

This machine is the BLE peripheral (GATT server); the phone is the central.
The translation between app commands and POD messages is the Hub (bridge/hub.py); this
package only carries the same JSON commands and state over Bluetooth.
Link specification: docs/link-protocol.md.

  link.py    this file: framing, and BleBridge (Hub <-> any peripheral)
  macos.py   the radio side on macOS (CoreBluetooth)
  bluez.py   the radio side on Linux (BlueZ)
A new operating system or radio is one more file with a Peripheral class, chosen in make_peripheral().

  bridge/server.py --ble              normal use (USB or --demo, plus the BLE link)
  bridge/ble/link.py --selftest       framing + bridge loopback against the simulator (no Bluetooth needed)
  bridge/ble/link.py --advertise      bring the peripheral up alone and log what happens (permission check)
"""
import json
import os
import queue
import sys
import threading
import time
import zlib

SERVICE_UUID = "7A1E0001-5F2B-4C1D-9A3E-50D0D500B1E0"
RX_UUID = "7A1E0002-5F2B-4C1D-9A3E-50D0D500B1E0"      # phone -> bridge: write / write without response
TX_UUID = "7A1E0003-5F2B-4C1D-9A3E-50D0D500B1E0"      # bridge -> phone: notify
INFO_UUID = "7A1E0004-5F2B-4C1D-9A3E-50D0D500B1E0"    # read: present on a bridge that wants the phone paired (BlueZ backend)
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))
from bridge.versions import PROTOCOL as LINK_VERSION  # noqa: E402  (what "hello" is answered with)
DEVICE_NAME = "PODHD Link"
FLAG_DEFLATE = 0x01
START = 0x80
DEFLATE_FROM = 160            # payloads shorter than this are sent as they are
MIN_STATE_INTERVAL = 0.08     # seconds between state pushes to the phone


# ---- framing (pure Python; the Android side mirrors it) ---------------------
def pack(obj):
    """Object -> message bytes: [flags][length u24 LE][payload]. Payload is UTF-8 JSON, zlib-deflated when that is smaller."""
    payload, flags = json.dumps(obj, separators=(",", ":")).encode("utf-8"), 0
    if len(payload) >= DEFLATE_FROM:
        z = zlib.compress(payload, 6)
        if len(z) < len(payload):
            payload, flags = z, FLAG_DEFLATE
    return bytes([flags]) + len(payload).to_bytes(3, "little") + payload


def unpack(flags, payload):
    if flags & FLAG_DEFLATE:
        payload = zlib.decompress(payload)
    return json.loads(payload.decode("utf-8"))


class Chunker:
    """Cuts messages into ATT-sized chunks. Chunk byte 0: bit 7 = first chunk of a message, bits 0-6 = running chunk counter."""

    def __init__(self):
        self.n = 0

    def split(self, message, size):
        out, step = [], max(size, 6) - 1
        for i in range(0, len(message), step):
            out.append(bytes([(START if i == 0 else 0) | self.n]) + message[i:i + step])
            self.n = (self.n + 1) & 0x7F
        return out


class Reassembler:
    """Inverse of Chunker. A counter jump means chunks were lost: the partial message is dropped and `gaps` goes up."""

    def __init__(self):
        self.expect, self.buf, self.need, self.flags, self.gaps = None, None, 0, 0, 0

    def feed(self, chunk):
        if not chunk:
            return []
        head, count = chunk[0], chunk[0] & 0x7F
        if self.expect is not None and count != self.expect:
            self.gaps += 1
            self.buf = None
        self.expect = (count + 1) & 0x7F
        if head & START:
            if len(chunk) < 5:
                self.buf = None
                return []
            self.flags, self.need, self.buf = chunk[1], int.from_bytes(chunk[2:5], "little"), bytearray(chunk[5:])
        elif self.buf is None:
            return []
        else:
            self.buf += chunk[1:]
        if len(self.buf) < self.need:
            return []
        data, self.buf = bytes(self.buf[:self.need]), None
        try:
            return [unpack(self.flags, data)]
        except Exception:
            self.gaps += 1
            return []


def make_peripheral(*args, **kwargs):
    """The GATT server for this operating system."""
    if sys.platform.startswith("linux"):
        from bridge.ble import bluez
        return bluez.Peripheral(*args, **kwargs)
    from bridge.ble import macos
    return macos.Peripheral(*args, **kwargs)


# ---- bridge: Hub <-> BLE ------------------------------------------------------
class BleBridge:
    """Feeds phone commands into the Hub and pushes Hub state to the phone."""

    def __init__(self, hub, peripheral=None, log=print):
        self.hub, self.log = hub, log
        self.peripheral = peripheral or make_peripheral(self._on_chunk, self._on_subscribe, self._on_unsubscribe, log=log)
        self._rx = {}
        self._full = threading.Event()
        self._names_sent = None

    def start(self):
        self.peripheral.start()
        threading.Thread(target=self._pump, daemon=True).start()
        return self

    def _on_subscribe(self, cid):
        self._rx[cid] = Reassembler()
        self._full.set()

    def _on_unsubscribe(self, cid):
        self._rx.pop(cid, None)

    def _on_chunk(self, cid, data):
        rx = self._rx.setdefault(cid, Reassembler())
        for obj in rx.feed(data):
            self._handle(obj, cid)

    def _handle(self, obj, cid=""):
        if not isinstance(obj, dict):
            return
        op, rid = obj.get("op"), obj.get("rid")          # "rid" = request id; "id" is taken (parameter id)
        if op == "link":                                 # from the phone shell, not the page: facts about the connection
            self.peripheral.set_mtu(cid, obj.get("mtu"))
            result = {"ok": True, "link": LINK_VERSION}
        elif op in ("hello", "sync"):
            self._full.set()
            result = {"ok": True, "link": LINK_VERSION}
        elif op == "pairing":                            # a paired phone lets one more device in
            seconds = self.peripheral.open_pairing()
            result = {"ok": True, "seconds": seconds} if seconds else {"ok": False, "error": "This bridge does not use pairing"}
        else:
            try:
                result = self.hub.command({k: v for k, v in obj.items() if k != "rid"})
            except Exception as e:
                result = {"ok": False, "error": str(e)}
        if rid is not None or not result.get("ok"):
            self.peripheral.send(pack(dict(result, t="reply", rid=rid)))

    def _pump(self):
        sub = self.hub.subscribe()
        while True:
            try:
                payload = sub.get(timeout=0.5)
            except queue.Empty:
                payload = None
            if not self.peripheral.connected:
                continue
            if self._full.is_set():
                self._full.clear()
                self._names_sent = None
                state = self.hub.state()
            elif payload is not None:
                state = json.loads(payload)
            else:
                continue
            self._send_state(state)
            time.sleep(MIN_STATE_INTERVAL)

    def _send_state(self, state):
        names = {"t": "names", "setlists": state.pop("setlists"), "names": state.pop("names")}
        fingerprint = json.dumps(names, sort_keys=True)
        if fingerprint != self._names_sent:
            self._names_sent = fingerprint
            self.peripheral.send(pack(names), key="names")
        self.peripheral.send(pack(dict(state, t="state")), key="state")


# ---- self-test (no Bluetooth) ---------------------------------------------------
def selftest():
    import random
    random.seed(1)
    ok = True

    def check(cond, what):
        nonlocal ok
        ok = ok and bool(cond)
        print(("PASS " if cond else "FAIL ") + what)

    # framing
    tx, rx, sent, got = Chunker(), Reassembler(), [], []
    for i in range(300):
        obj = {"i": i, "s": "x" * random.choice([0, 3, 150, 700, 6000]), "f": random.random(), "u": "é–½"}
        sent.append(obj)
        for chunk in tx.split(pack(obj), random.choice([20, 23, 185, 244, 512])):
            got += rx.feed(chunk)
    check(got == sent and rx.gaps == 0, "300 messages survive chunking at 20..512 bytes, in order")
    big = {"blob": [random.random() for _ in range(20000)]}
    check(sum((rx.feed(c) for c in tx.split(pack(big), 185)), []) == [big], "a %d-byte message round-trips" % len(pack(big)))
    chunks = tx.split(pack({"a": "".join(random.choice("abcdefghijklmnopqrstuvwxyz0123456789") for _ in range(900))}), 100)
    out = sum((rx.feed(c) for i, c in enumerate(chunks) if i != 3), [])
    after = sum((rx.feed(c) for c in tx.split(pack({"b": 1}), 100)), [])
    check(out == [] and rx.gaps == 1 and after == [{"b": 1}], "a lost chunk drops that message only; the next one arrives")
    check(pack({"op": "enable", "slot": 7, "on": False})[0] == 0 and pack({"s": "a" * 400})[0] == FLAG_DEFLATE, "short messages plain, long ones deflated")

    # bridge loopback against the simulator
    from bridge.hub import Hub, SimPod

    class FakePeripheral:
        connected = True

        def __init__(self):
            self.rx, self.inbox, self.chunker = Reassembler(), queue.Queue(), Chunker()

        def start(self):
            pass

        def set_mtu(self, cid, mtu):
            self.mtu = (cid, mtu)

        def open_pairing(self):
            return 180

        def send(self, message, key=None):                     # what the phone would receive
            for chunk in self.chunker.split(message, 185):
                for obj in self.rx.feed(chunk):
                    self.inbox.put(obj)

    hub = Hub(SimPod(), "demo")
    fake = FakePeripheral()
    bridge = BleBridge(hub, peripheral=fake, log=lambda *a: None).start()
    phone = Chunker()

    def phone_send(obj):
        for chunk in phone.split(pack(obj), 185):
            bridge._on_chunk("phone", chunk)

    def wait_for(pred, timeout=3.0):
        end = time.time() + timeout
        while time.time() < end:
            try:
                m = fake.inbox.get(timeout=0.1)
            except queue.Empty:
                continue
            if pred(m):
                return m
        return None

    time.sleep(0.5)
    bridge._on_subscribe("phone")
    phone_send({"op": "link", "mtu": 517})
    check(fake.mtu == ("phone", 517), "the phone shell's link message sets the packet size")
    phone_send({"op": "hello", "v": LINK_VERSION, "rid": 1})
    names = wait_for(lambda m: m.get("t") == "names")
    check(names and len(names["setlists"]) == 8 and names["names"][0][13] == "Little Man", "hello -> preset names (8 set lists, 04B Little Man)")
    state = wait_for(lambda m: m.get("t") == "state")
    check(state and state["patch"]["name"] == "Little Man" and "names" not in state, "hello -> current state without the name table")
    phone_send({"op": "param", "slot": 7, "id": 0x3F100001, "value": 0.25, "rid": 2})
    reply = wait_for(lambda m: m.get("t") == "reply" and m.get("rid") == 2)
    check(reply and reply["ok"], "command acknowledged with its id")
    state = wait_for(lambda m: m.get("t") == "state" and m["patch"]["fx"][3]["params"][0]["display"] == "25%")
    check(state and state["dirty"], "parameter change comes back in the next state (THRESH 25%, edited)")
    hub.dev._emit(0x13, [0, 7, 0])                             # as if a footswitch was pressed on the POD
    state = wait_for(lambda m: m.get("t") == "state" and m["patch"]["fx"][3]["enabled"] is False)
    check(state, "a footswitch press on the device reaches the phone")
    phone_send({"op": "select", "preset": 14})
    state = wait_for(lambda m: m.get("t") == "state" and m["preset"] == 14)
    check(state and state["patch"]["name"] == "SprechenSieBlues", "preset change from the phone")
    phone_send({"op": "store", "rid": 3, "setlist": 9})
    reply = wait_for(lambda m: m.get("t") == "reply" and m.get("rid") == 3)
    check(reply and not reply["ok"] and "out of range" in reply["error"], "refused command returns the reason")
    phone_send({"op": "store", "rid": 5, "name": "Saved By Phone"})
    reply = wait_for(lambda m: m.get("t") == "reply" and m.get("rid") == 5)
    check(reply and reply["ok"] and reply["name"] == "Saved By Phone" and reply["preset"] == 14, "save to the POD answers when the unit holds it")
    phone_send({"op": "pairing", "rid": 4})
    reply = wait_for(lambda m: m.get("t") == "reply" and m.get("rid") == 4)
    check(reply and reply["ok"] and reply["seconds"] == 180, "a paired phone can open pairing for another device")
    phone_send({"op": "nonsense"})
    reply = wait_for(lambda m: m.get("t") == "reply")
    check(reply and not reply["ok"], "unknown command is reported even without an id")
    print("RESULT", "ok" if ok else "FAILED")
    return 0 if ok else 1


def advertise_only():
    p = make_peripheral(lambda cid, data: print("BLE: %d bytes from %s: %s" % (len(data), cid[-8:], data[:24].hex()), flush=True),
                        lambda cid: None, lambda cid: None, log=lambda *a: print(*a, flush=True))
    p.start()
    print("waiting for Bluetooth (macOS may ask to allow Bluetooth for the terminal app) - Ctrl-C to stop", flush=True)
    seconds = float(sys.argv[sys.argv.index("--advertise") + 1]) if len(sys.argv) > sys.argv.index("--advertise") + 1 else 1e9
    end = time.time() + seconds
    while time.time() < end:
        time.sleep(0.5)
    print("status:", p.status)


if __name__ == "__main__":
    if "--selftest" in sys.argv:
        sys.exit(selftest())
    if "--advertise" in sys.argv:
        advertise_only()
    else:
        print(__doc__)
