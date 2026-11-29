#!/usr/bin/env python3
"""Word-level diff of two 0x1000-byte patches, annotated with slot/field.

usage: research/tools/tonediff.py A.bin B.bin
"""
import struct
import sys

SLOT_NAMES = ["ampA", "ampB", "cabA", "cabB"] + ["fx%d" % i for i in range(1, 9)]   # buffer order
FIELDS = ["paramId", "value", "heel", "toe", "ctl/pad"]


def where(off):
    if off < 0x20:
        return "name"
    if off < 0x28:
        return "header"
    if off < 0xC28:
        s, r = divmod(off - 0x28, 0x100)
        if r < 4:
            return "%s modelId" % SLOT_NAMES[s]
        if r < 8:
            return "%s position" % SLOT_NAMES[s]
        if r < 16:
            return "%s hdr[%d..%d]" % (SLOT_NAMES[s], r - 8, r - 5)
        k, f = divmod(r - 16, 20)
        return "%s param%d %s" % (SLOT_NAMES[s], k, FIELDS[f // 4])
    return "tail+0x%03x" % (off - 0xC28)


def diff(a, b):
    out = []
    for off in range(0, 0x1000, 4):
        wa, wb = a[off:off + 4], b[off:off + 4]
        if wa != wb:
            ia, ib = struct.unpack("<I", wa)[0], struct.unpack("<I", wb)[0]
            fa, fb = struct.unpack("<f", wa)[0], struct.unpack("<f", wb)[0]
            out.append("  0x%03x %-22s %08x -> %08x   (%.4g -> %.4g)" % (off, where(off), ia, ib, fa, fb))
    return out


if __name__ == "__main__":
    lines = diff(open(sys.argv[1], "rb").read(), open(sys.argv[2], "rb").read())
    print("\n".join(lines) if lines else "identical")
