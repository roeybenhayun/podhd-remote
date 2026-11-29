#!/usr/bin/env python3
"""Fetch a tone via podprobe (GetTone, op 0x00) and optionally diff it against a file.

usage: research/tools/readback.py LOG.jsonl [--index 0xffffffff] [--save FILE] [--diff FILE]
Default index 0xffffffff = the edit buffer. Index = (setlist << 16) | preset.
"""
import argparse
import json
import os
import struct
import subprocess
import sys
import time

here = os.path.dirname(os.path.abspath(__file__))
ap = argparse.ArgumentParser()
ap.add_argument("log")
ap.add_argument("--index", default="0xffffffff")
ap.add_argument("--save")
ap.add_argument("--diff")
a = ap.parse_args()

start = os.path.getsize(a.log)
subprocess.check_output([sys.executable, os.path.join(here, "podcmd.py"), a.log, "send", "0", a.index, "--wait", "0.6"])
data = None
with open(a.log) as f:
    f.seek(start)
    for line in f:
        r = json.loads(line)
        if r.get("dir") == "recv" and r.get("op") == 1 and "data" in r:
            data = bytes.fromhex(r["data"])
if data is None:
    raise SystemExit("no tone reply")
if a.save:
    open(a.save, "wb").write(data)
print("tone %r (%d bytes)" % (data[:32].split(b"\0")[0].decode("latin1").rstrip(), len(data)))
if a.diff:
    old = open(a.diff, "rb").read()
    i = 0
    while i < len(data):
        if data[i] != old[i]:
            w = i & ~3
            ov, nv = struct.unpack_from("<I", old, w)[0], struct.unpack_from("<I", data, w)[0]
            of, nf = struct.unpack_from("<f", old, w)[0], struct.unpack_from("<f", data, w)[0]
            where = ""
            if 0x28 <= w < 0xC28:
                s, o = divmod(w - 0x28, 0x100)
                where = "slot-index %d +0x%02x" % (s, o)
                if o >= 16:
                    where += " (param %d field +%d)" % ((o - 16) // 20, (o - 16) % 20)
            print("  0x%03x: %08x -> %08x   (%.4f -> %.4f)   %s" % (w, ov, nv, of, nf, where))
            i = w + 4
        else:
            i += 1
