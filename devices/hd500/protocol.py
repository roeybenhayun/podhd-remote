#!/usr/bin/env python3
"""Standalone POD HD500 client over raw USB (libusb) - no Line 6 software.

Requires bulk interface 1 to be free (Line 6 kext detached / other OS).
Protocol reference: devices/hd500/README.md.

CLI:
  devices/hd500/protocol.py info                         current setlist/preset + edit buffer name
  devices/hd500/protocol.py tone [INDEX] [--save FILE]   read edit buffer (default) or (setlist<<16)|preset
  devices/hd500/protocol.py preset N [--setlist S]       select preset
  devices/hd500/protocol.py enable SLOT 0|1              bypass / enable
  devices/hd500/protocol.py param SLOT PARAMID VALUE     set float parameter (0.0-1.0)
  devices/hd500/protocol.py model SLOT MODELID           load a model into a slot
  devices/hd500/protocol.py send OP [ARG ...]            raw message (f:0.5 for float args)
  devices/hd500/protocol.py listen [SECONDS]             print everything the device sends
"""
import queue
import struct
import sys
import threading
import time

import usb.core
import usb.util

try:                                    # libusb bundled as a wheel (what the Mac uses)
    import libusb_package
    _find = libusb_package.find
except ImportError:                     # Linux: pyusb loads the system's libusb-1.0
    _find = usb.core.find

VID, PID = 0x0E41, 0x414D
IFACE, EP_OUT, EP_IN = 1, 0x01, 0x81
HOST, DEVICE, MSG_TYPE, SEQ = 0x05, 0x40, 0x0A, 0x01
FLAG_FIRST, FLAG_CONT = 0x01, 0x04
OUT_FRAGMENT = 0xFC          # payload bytes per fragment, host -> device (what the Line 6 kext uses)
OUT_CHUNK = 64               # bulk write size the kext uses
TONE_SIZE = 0x1000
EDIT_BUFFER = 0xFFFFFFFF
READ_TIMEOUT_MS = 1000

# opcodes
GET_TONE, TONE_DATA, WRITE_TONE, WRITE_ACK = 0x00, 0x01, 0x02, 0x03
LOAD_MODEL, MOVE_MODEL, ENABLE_MODEL = 0x11, 0x12, 0x13
SET_GLOBAL, GET_GLOBAL, GLOBAL_VALUE, GLOBAL_ACK = 0x20, 0x21, 0x22, 0x23
CUR_PRESET, GET_SETLIST_NAME, SETLIST_NAME, CUR_SETLIST = 0x27, 0x28, 0x29, 0x2C
SET_PARAM, SET_HEEL, SET_TOE, ASSIGN_CONTROLLER = 0x2D, 0x2E, 0x2F, 0x30
SET_TEMPO_SYNC, SET_SYS_PARAM, SYS_TEMPO = 0x14, 0x16, 0x17
GLOBAL_PRESET, GLOBAL_SETLIST = 8, 9


def f2w(x):
    return struct.unpack("<I", struct.pack("<f", x))[0]


def w2f(w):
    return struct.unpack("<f", struct.pack("<I", w))[0]


class Message:
    def __init__(self, op, args=(), data=b"", src=0, dst=0, seq=0):
        self.op, self.args, self.data = op, list(args), data
        self.src, self.dst, self.seq = src, dst, seq

    def __repr__(self):
        extra = " +%d bytes" % len(self.data) if self.data else ""
        return "<op %02x [%s]%s>" % (self.op, " ".join("%08x" % a for a in self.args), extra)


class PodHD:
    def __init__(self):
        self.dev = _find(idVendor=VID, idProduct=PID)
        if self.dev is None:
            raise RuntimeError("POD HD500 not found")
        if sys.platform.startswith("linux"):
            # A kernel with the Line 6 driver (snd-usb-podhd) binds the interface; take it over.
            try:
                if self.dev.is_kernel_driver_active(IFACE):
                    self.dev.detach_kernel_driver(IFACE)
            except (NotImplementedError, usb.core.USBError):
                pass
        usb.util.claim_interface(self.dev, IFACE)
        self._partial = None
        self._want = 0
        self.errors = 0
        # One thread owns bulk IN with a long fixed timeout. Short per-call
        # timeouts make libusb abort the pipe on macOS, which races with
        # incoming bursts (expression pedal) and ends in I/O errors.
        self._packets = queue.Queue()
        self.on_lost = None                  # called once, from the reader thread, when the device is gone
        self._running = True
        self._reader = threading.Thread(target=self._read_loop, daemon=True)
        self._reader.start()
        self.drain()

    def close(self):
        self._running = False
        self._reader.join(READ_TIMEOUT_MS / 1000.0 + 0.5)
        usb.util.release_interface(self.dev, IFACE)
        usb.util.dispose_resources(self.dev)

    def _read_loop(self):
        while self._running:
            try:
                pkt = bytes(self.dev.read(EP_IN, 512, timeout=READ_TIMEOUT_MS))
            except usb.core.USBError as e:
                if e.errno in (60, 110) or "timed out" in str(e).lower():
                    continue
                if e.errno == 19 or "no such device" in str(e).lower():     # unplugged or switched off
                    self._running = False
                    if self.on_lost:
                        self.on_lost()
                    return
                self.errors += 1
                self._packets.put(e)
                try:
                    self.dev.clear_halt(EP_IN)
                except usb.core.USBError:
                    pass
                time.sleep(0.05)
                continue
            if pkt:
                self._packets.put(pkt)

    # ---- wire level -------------------------------------------------------
    def send(self, op, args=(), data=b""):
        nwords = 1 + len(args) + len(data) // 4
        payload = struct.pack("<%dI" % (2 + len(args)),
                              (DEVICE << 24) | (MSG_TYPE << 16) | nwords,
                              (op << 24) | (HOST << 8) | SEQ, *args) + data
        wire = b""
        for i in range(0, len(payload), OUT_FRAGMENT):
            part = payload[i:i + OUT_FRAGMENT]
            wire += bytes([len(part), 0, FLAG_FIRST if i == 0 else FLAG_CONT, 0]) + part
        for i in range(0, len(wire), OUT_CHUNK):
            self.dev.write(EP_OUT, wire[i:i + OUT_CHUNK], timeout=1000)

    def _read_packet(self, timeout_s):
        try:
            item = self._packets.get(timeout=max(timeout_s, 0.001))
        except queue.Empty:
            return None
        if isinstance(item, Exception):
            print("USB read error (recovered): %s" % item, file=sys.stderr, flush=True)
            self._partial = None          # a fragment may have been lost
            return None
        return item

    def recv(self, timeout=1.0):
        """Return the next complete Message, or None on timeout."""
        deadline = time.time() + timeout
        while True:
            left = deadline - time.time()
            if left <= 0:
                return None
            pkt = self._read_packet(left)
            if not pkt or len(pkt) < 4:
                continue
            n, flag = pkt[0], pkt[2]
            body = pkt[4:4 + n]
            if flag == FLAG_FIRST:
                self._partial = body
                w0, = struct.unpack_from("<I", body, 0)
                self._want = 4 + 4 * (w0 & 0xFFFF)
            elif flag == FLAG_CONT and self._partial is not None:
                self._partial += body
            else:
                continue
            if len(self._partial) >= self._want:
                raw, self._partial = self._partial[:self._want], None
                return self._parse(raw)

    @staticmethod
    def _parse(raw):
        w0, w1 = struct.unpack_from("<II", raw, 0)
        op = w1 >> 24
        rest = raw[8:]
        if len(rest) >= TONE_SIZE:                       # tone payloads: keep as bytes
            nargs = (len(rest) - TONE_SIZE) // 4
            args = struct.unpack_from("<%dI" % nargs, rest, 0)
            data = rest[4 * nargs:]
        else:
            args, data = struct.unpack("<%dI" % (len(rest) // 4), rest), b""
        return Message(op, args, data, src=(w1 >> 8) & 0xFF, dst=w0 >> 24, seq=w1 & 0xFF)

    def drain(self, quiet=0.15):
        out = []
        while True:
            m = self.recv(quiet)
            if m is None:
                return out
            out.append(m)

    def request(self, op, args=(), want=None, timeout=2.0, data=b""):
        """Send and wait for a reply opcode. Other messages are returned in .extra."""
        self.send(op, args, data)
        extra, deadline = [], time.time() + timeout
        while time.time() < deadline:
            m = self.recv(deadline - time.time())
            if m is None:
                break
            if want is None or m.op == want:
                m.extra = extra
                return m
            extra.append(m)
        raise TimeoutError("no reply %r to op %02x (got %r)" % (want, op, extra))

    # ---- operations -------------------------------------------------------
    def get_tone(self, index=EDIT_BUFFER):
        return self.request(GET_TONE, [index], want=TONE_DATA).data

    def write_tone(self, data, index=EDIT_BUFFER):
        """Write a 0x1000-byte patch. index EDIT_BUFFER = live edit buffer (not stored);
        any other index overwrites a stored preset. Returns the status word (0 = ok)."""
        assert len(data) == TONE_SIZE
        return self.request(WRITE_TONE, [index], want=WRITE_ACK, timeout=3.0, data=data).args[0]

    def get_global(self, pid):
        return self.request(GET_GLOBAL, [pid], want=GLOBAL_VALUE).args[2]

    def current(self):
        return self.get_global(GLOBAL_SETLIST), self.get_global(GLOBAL_PRESET)

    def select_preset(self, preset, setlist=None):
        """Returns the new edit buffer the device pushes after the switch."""
        if setlist is not None:
            self.request(SET_GLOBAL, [0, GLOBAL_SETLIST, setlist], want=GLOBAL_ACK)
            self.drain(0.4)
        return self.request(SET_GLOBAL, [0, GLOBAL_PRESET, preset], want=TONE_DATA, timeout=3.0).data

    def enable(self, slot, on):
        self.send(ENABLE_MODEL, [0, slot, 1 if on else 0])

    def set_param(self, slot, pid, value):
        if isinstance(value, float):
            self.send(SET_PARAM, [0, slot, 1, pid, f2w(value)])
        else:
            self.send(SET_PARAM, [0, slot, 0, pid, value])

    def set_pedal_range(self, slot, pid, heel=None, toe=None):
        if heel is not None:
            self.send(SET_HEEL, [0, slot, 1, pid, f2w(heel)])
        if toe is not None:
            self.send(SET_TOE, [0, slot, 1, pid, f2w(toe)])

    def assign_controller(self, slot, pid, controller):
        """controller: 0 none, 1 EXP-1, 2 EXP-2. The device applies the pedal position at once."""
        self.send(ASSIGN_CONTROLLER, [0, slot, 0, pid, controller])

    def set_tempo_sync(self, slot, note):
        """note 0 = off (free time); other values pick a note division (table not decoded)."""
        self.send(SET_TEMPO_SYNC, [0, slot, note])

    def set_sys_param(self, pid, value):
        """Patch-level system parameter (devices/hd500/tables/sysparams.tsv): mixer, inputs, mic, cab, E.R.
        Pass a float for float parameters (e.g. 0x2C path A level in dB), an int otherwise."""
        if isinstance(value, float):
            self.send(SET_SYS_PARAM, [0, 1, pid, f2w(value)])
        else:
            self.send(SET_SYS_PARAM, [0, 0, pid, value])

    def set_tempo(self, bpm):
        self.send(SET_SYS_PARAM, [0, 1, SYS_TEMPO, f2w(float(bpm))])

    def move(self, slot_a_index, slot_b_index):
        """Swap the chain positions of two blocks (patch-buffer indexes 4..11 = FX 1..8).
        There is no working move message; like the editor, rewrite the edit buffer."""
        b = bytearray(self.get_tone())
        oa, ob = 0x28 + slot_a_index * 0x100 + 4, 0x28 + slot_b_index * 0x100 + 4
        b[oa:oa + 4], b[ob:ob + 4] = bytes(b[ob:ob + 4]), bytes(b[oa:oa + 4])
        return self.write_tone(bytes(b))

    def load_model(self, slot, model):
        self.send(LOAD_MODEL, [0, slot, model])

    def setlist_name(self, setlist):
        m = self.request(GET_SETLIST_NAME, [setlist], want=SETLIST_NAME)
        return struct.pack("<4I", *m.args[1:5]).decode("latin1").rstrip()


def _num(s):
    return f2w(float(s[2:])) if s.startswith("f:") else int(s, 0) & 0xFFFFFFFF


def main():
    argv = sys.argv[1:]
    cmd = argv[0] if argv else "info"
    pod = PodHD()
    try:
        if cmd == "info":
            sl, p = pod.current()
            name = pod.get_tone()[:32].split(b"\0")[0].decode("latin1").rstrip()
            print("setlist %d (%s)  preset %d (%02d%s)  edit buffer: %r"
                  % (sl, pod.setlist_name(sl), p, p // 4 + 1, "ABCD"[p % 4], name))
        elif cmd == "tone":
            save = None
            if "--save" in argv:
                i = argv.index("--save")
                save = argv[i + 1]
                del argv[i:i + 2]
            idx = int(argv[1], 0) if len(argv) > 1 else EDIT_BUFFER
            data = pod.get_tone(idx)
            print("tone %r, %d bytes" % (data[:32].split(b"\0")[0].decode("latin1").rstrip(), len(data)))
            if save:
                open(save, "wb").write(data)
        elif cmd == "preset":
            sl = int(argv[argv.index("--setlist") + 1]) if "--setlist" in argv else None
            data = pod.select_preset(int(argv[1]), sl)
            print("now:", repr(data[:32].split(b"\0")[0].decode("latin1").rstrip()))
        elif cmd == "enable":
            pod.enable(int(argv[1]), int(argv[2]))
            print(pod.drain(0.4))
        elif cmd == "param":
            pod.set_param(int(argv[1]), int(argv[2], 0), float(argv[3]))
            print(pod.drain(0.4))
        elif cmd == "model":
            pod.load_model(int(argv[1]), int(argv[2], 0))
            print(pod.drain(0.6))
        elif cmd == "send":
            pod.send(_num(argv[1]), [_num(a) for a in argv[2:]])
            for m in pod.drain(0.8):
                print(m)
        elif cmd == "listen":
            end = time.time() + (float(argv[1]) if len(argv) > 1 else 10)
            t0 = time.time()
            while time.time() < end:
                m = pod.recv(0.5)
                if m:
                    print("%7.2f  %r" % (time.time() - t0, m), flush=True)
        else:
            raise SystemExit(__doc__)
    finally:
        pod.close()


if __name__ == "__main__":
    main()
