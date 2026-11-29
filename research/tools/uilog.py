#!/usr/bin/env python3
"""Print send/recv records appended to a probe log after line N, collapsing streams.

usage: research/tools/uilog.py LOG START_LINE
"""
import json
import struct
import sys


def f(w):
    return struct.unpack("<f", struct.pack("<I", w))[0]


def show(r):
    a = r.get("args", [])
    s = "%s %02x [%s]" % (r["dir"], r["op"], " ".join("%x" % x for x in a))
    if a and a[-1] > 0xFFFF:
        s += "  (last arg as float %.4f)" % f(a[-1])
    if "data" in r:
        s += " +data"
    return s


last, n, lastrec = None, 0, None
for i, line in enumerate(open(sys.argv[1])):
    if i < int(sys.argv[2]):
        continue
    try:
        r = json.loads(line)
    except ValueError:
        continue
    if r["dir"] not in ("send", "recv"):
        continue
    key = (r["dir"], r["op"], tuple(r.get("args", [])[:-1]))
    if key == last:
        n += 1
        lastrec = r
        continue
    if n:
        print("    ... %d more, ending %s" % (n, show(lastrec)))
    last, n = key, 0
    print(show(r))
if n:
    print("    ... %d more, ending %s" % (n, show(lastrec)))
