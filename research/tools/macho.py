#!/usr/bin/env python3
"""Minimal Mach-O (x86_64, thin) reader: fetch bytes by virtual address and
look up symbols from the nm dump in research/notes/static/editor-symbols.txt.

usage: research/tools/macho.py SYMBOL_OR_HEXADDR [SIZE]     -> hexdump
"""
import os
import struct
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
BIN = "/Applications/Line6/POD HD500 Edit.app/Contents/MacOS/POD HD500 Edit"
SYMS = os.path.join(HERE, "..", "notes", "static", "editor-symbols.txt")


class MachO:
    def __init__(self, path=BIN):
        self.data = open(path, "rb").read()
        magic, _, _, _, ncmds, _, _, _ = struct.unpack_from("<8I", self.data, 0)
        assert magic == 0xFEEDFACF, "expected thin 64-bit Mach-O"
        self.segs = []
        off = 32
        for _ in range(ncmds):
            cmd, size = struct.unpack_from("<2I", self.data, off)
            if cmd == 0x19:  # LC_SEGMENT_64
                vmaddr, vmsize, fileoff, filesize = struct.unpack_from("<4Q", self.data, off + 24)
                self.segs.append((vmaddr, vmsize, fileoff, filesize))
            off += size
        self.syms, self.addrs = {}, []
        for line in open(SYMS):
            parts = line.rstrip("\n").split(" ", 2)
            if len(parts) == 3 and len(parts[0]) == 16 and parts[1] != "U":
                a = int(parts[0], 16)
                self.syms.setdefault(parts[2], a)
                self.addrs.append(a)
        self.addrs = sorted(set(self.addrs))

    def read(self, vm, n):
        for vmaddr, vmsize, fileoff, filesize in self.segs:
            if vmaddr <= vm < vmaddr + vmsize:
                o = vm - vmaddr
                chunk = self.data[fileoff + o: fileoff + min(o + n, filesize)] if o < filesize else b""
                return chunk + bytes(n - len(chunk))  # zero-fill (bss)
        raise ValueError("unmapped address %#x" % vm)

    def cstr(self, vm, maxlen=256):
        b = self.read(vm, maxlen)
        return b.split(b"\0", 1)[0].decode("latin1")

    def sym(self, name):
        return self.syms[name]

    def size_of(self, name):
        """Distance to the next symbol: an upper bound on the object's size."""
        a = self.syms[name]
        import bisect
        i = bisect.bisect_right(self.addrs, a)
        return self.addrs[i] - a if i < len(self.addrs) else 0


def hexdump(b, base=0):
    for i in range(0, len(b), 16):
        row = b[i:i + 16]
        print("%08x  %-47s  %s" % (base + i, " ".join("%02x" % c for c in row),
                                   "".join(chr(c) if 32 <= c < 127 else "." for c in row)))


if __name__ == "__main__":
    m = MachO()
    arg = sys.argv[1]
    if arg in m.syms:
        addr, n = m.sym(arg), m.size_of(arg)
    else:
        addr, n = int(arg, 16), 64
    if len(sys.argv) > 2:
        n = int(sys.argv[2], 0)
    print("%s @ %#x, %d bytes" % (arg, addr, n))
    hexdump(m.read(addr, n), addr)
