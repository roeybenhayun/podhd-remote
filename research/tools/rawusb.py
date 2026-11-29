#!/usr/bin/env python3
"""Talk to the POD HD500 directly over USB (no Line 6 editor, no kext).

Needs interface 1 to be free: quit POD HD500 Edit and unload the kext
(`sudo kextunload -b com.line6.driver.xtaudio`).

Framing is the hypothesis from docs/journal/02 (static analysis of the kext):
  fragment = [len, 0, flag, 0] + up to 252 payload bytes   flag 1 = first, 4 = continuation
  payload  = LE words: (dst<<24 | 0x0A<<16 | nwords-1), (op<<24 | src<<8 | seq), args...
  written to bulk OUT 0x01 in 64-byte transfers; replies on bulk IN 0x81.

usage:
  research/tools/rawusb.py listen [SECONDS]            just dump whatever the device sends
  research/tools/rawusb.py send OP [ARG ...]           send one message, dump replies   (f:0.5 = float)
options: --chunk N (bulk write size, default 64)  --b1 N --b3 N (unknown header bytes)
         --wait SECONDS (default 1.5)
"""
import struct
import sys
import time

import libusb_package
import usb.core
import usb.util

VID, PID = 0x0E41, 0x414D
IFACE, EP_OUT, EP_IN = 1, 0x01, 0x81
DST, SRC, SEQ = 0x40, 0x05, 0x01
FRAG = 0xFC


def num(s):
    if s.startswith("f:"):
        return struct.unpack("<I", struct.pack("<f", float(s[2:])))[0]
    return int(s, 0) & 0xFFFFFFFF


def build_message(op, args, data=b""):
    nwords = 1 + len(args) + len(data) // 4          # words after word0
    w0 = (DST << 24) | (0x0A << 16) | nwords
    w1 = (op << 24) | (SRC << 8) | SEQ
    return struct.pack("<%dI" % (2 + len(args)), w0, w1, *args) + data


def fragments(msg, b1=0, b3=0):
    out = b""
    for i in range(0, len(msg), FRAG):
        part = msg[i:i + FRAG]
        out += bytes([len(part), b1, 0x01 if i == 0 else 0x04, b3]) + part
    return out


def hexdump(b, prefix=""):
    for i in range(0, len(b), 16):
        row = b[i:i + 16]
        print("%s%04x  %-47s  %s" % (prefix, i, " ".join("%02x" % c for c in row),
                                     "".join(chr(c) if 32 <= c < 127 else "." for c in row)))


def open_device():
    dev = libusb_package.find(idVendor=VID, idProduct=PID)
    if dev is None:
        raise SystemExit("POD HD500 not found")
    try:
        usb.util.claim_interface(dev, IFACE)
    except usb.core.USBError as e:
        raise SystemExit("cannot claim interface %d (%s) - is the Line 6 kext still loaded?" % (IFACE, e))
    return dev


def read_all(dev, seconds):
    t0, total = time.time(), 0
    while time.time() - t0 < seconds:
        try:
            data = bytes(dev.read(EP_IN, 4096, timeout=200))
        except usb.core.USBError as e:
            if e.errno in (60, 110) or "timed out" in str(e).lower():
                continue
            raise
        if data:
            total += len(data)
            print("IN  %d bytes @ %.3fs" % (len(data), time.time() - t0))
            hexdump(data, "    ")
    return total


def main():
    argv = sys.argv[1:]
    opt = {"--chunk": 64, "--b1": 0, "--b3": 0, "--wait": 1.5}
    for k in list(opt):
        if k in argv:
            i = argv.index(k)
            opt[k] = float(argv[i + 1]) if k == "--wait" else int(argv[i + 1], 0)
            del argv[i:i + 2]
    cmd = argv[0]
    dev = open_device()
    try:
        if cmd == "listen":
            n = read_all(dev, float(argv[1]) if len(argv) > 1 else 5)
            print("total %d bytes" % n)
        elif cmd == "send":
            wire = fragments(build_message(num(argv[1]), [num(a) for a in argv[2:]]), opt["--b1"], opt["--b3"])
            print("OUT %d bytes" % len(wire))
            hexdump(wire, "    ")
            chunk = opt["--chunk"]
            for i in range(0, len(wire), chunk):
                dev.write(EP_OUT, wire[i:i + chunk], timeout=1000)
            n = read_all(dev, opt["--wait"])
            print("total %d bytes in" % n)
    finally:
        usb.util.release_interface(dev, IFACE)
        usb.util.dispose_resources(dev)


if __name__ == "__main__":
    main()
