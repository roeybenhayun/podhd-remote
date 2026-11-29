#!/usr/bin/env python3
"""Summarise a `podhd.py listen` capture: group bursts and decode known messages.

usage: research/tools/events.py research/captures/FILE.txt
"""
import re
import struct
import sys


def f(w):
    return struct.unpack("<f", struct.pack("<I", w))[0]


rows = []
for line in open(sys.argv[1]):
    m = re.match(r"\s*([\d.]+)\s+<op ([0-9a-f]{2}) \[(.*?)\](.*)>", line)
    if m:
        rows.append((float(m.group(1)), int(m.group(2), 16), [int(x, 16) for x in m.group(3).split()], m.group(4).strip()))

KEYLEN = {0x2D: 4, 0x2E: 4, 0x2F: 4, 0x15: 4, 0x35: 2, 0x13: 2, 0x16: 3, 0x20: 2, 0x14: 2, 0x11: 2, 0x12: 1}
groups = []
for t, op, a, extra in rows:
    key = (op, tuple(a[:KEYLEN.get(op, 0)]))
    if groups and groups[-1]["key"] == key and t - groups[-1]["t1"] < 1.5 and not extra:
        g = groups[-1]
        g["t1"], g["last"] = t, a
        g["n"] += 1
        g["vals"].append(a[-1] if a else 0)
    else:
        groups.append({"key": key, "t0": t, "t1": t, "n": 1, "first": a, "last": a, "extra": extra, "vals": [a[-1] if a else 0]})


def show(op, a):
    if op in (0x2D, 0x2E, 0x2F, 0x15) and len(a) == 5:
        return "slot %d param %#x %s" % (a[1], a[3], "%.3f" % f(a[4]) if a[2] == 1 else "int %d" % a[4])
    if op == 0x35 and len(a) == 3:
        return "ctl %d value %.3f" % (a[1], f(a[2]))
    if op in (0x16,) and len(a) == 4:
        return "which %d id %#x %s" % (a[0], a[2], "%.3f" % f(a[3]) if a[1] == 1 else "int %d" % a[3])
    if op == 0x20 and len(a) == 3:
        return "global %d %s" % (a[1], "%.3f" % f(a[2]) if a[0] == 1 else "int %d" % a[2])
    return " ".join("%08x" % x for x in a)


for g in groups:
    op = g["key"][0]
    rng = ""
    if g["n"] > 1 and op in (0x2D, 0x35, 0x16, 0x20, 0x2E, 0x2F):
        try:
            fv = [f(v) for v in g["vals"]]
            rng = "  range %.3f..%.3f" % (min(fv), max(fv))
        except Exception:
            pass
    print("%6.1f-%6.1f  op %02x x%-4d %s%s%s %s" % (
        g["t0"], g["t1"], op, g["n"], show(op, g["first"]),
        "  ->  " + show(op, g["last"]) if g["n"] > 1 else "", rng, g["extra"]))
