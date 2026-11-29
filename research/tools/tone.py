#!/usr/bin/env python3
"""Decode an L6P18ToneBuffer (one POD HD500 patch, 0x1000 bytes).

Layout comes from the Objective-C type encoding of L6X4E_AppShell in the editor
binary (see devices/hd500/tables/patch-format.md). Field meanings marked '?' are still
guesses.

usage: research/tools/tone.py FILE.bin [--raw]
"""
import os
import struct
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

SLOT_SIZE = 0x100
SLOTS_OFF = 0x28
NSLOTS = 12
PARAM_SIZE = 20
SLOT_ROLE = ["amp A", "amp B", "cab A", "cab B"] + ["fx %d" % i for i in range(1, 9)]


def model_names():
    try:
        import dump_models
        from macho import MachO
        m = MachO()
        names = dump_models.lang_group("MDLS")
        out = {}
        for t in dump_models.FX_TABLES:
            for cc, mid in dump_models.fx_table(m, t):
                out[mid] = names.get(dump_models.fourcc(cc), dump_models.fourcc(cc))
        return out
    except Exception:
        return {}


def parse(b):
    assert len(b) == 0x1000, len(b)
    tone = {
        "name": b[:32].split(b"\0")[0].decode("latin1").rstrip(),
        "w20": struct.unpack_from("<I", b, 0x20)[0],
        "w24": struct.unpack_from("<I", b, 0x24)[0],
        "slots": [],
        "tail": b[SLOTS_OFF + NSLOTS * SLOT_SIZE:],
    }
    for i in range(NSLOTS):
        o = SLOTS_OFF + i * SLOT_SIZE
        model, w4 = struct.unpack_from("<II", b, o)
        hdr = b[o + 8:o + 16]
        params = []
        for p in range(12):
            po = o + 16 + p * PARAM_SIZE
            pid, = struct.unpack_from("<I", b, po)
            raw = b[po + 4:po + 16]
            flags = b[po + 16:po + 20]
            if pid == 0 and raw == bytes(12) and flags == bytes(4):
                continue
            params.append({
                "id": pid,
                "f": struct.unpack("<3f", raw),
                "i": struct.unpack("<3I", raw),
                "flags": flags,
            })
        tone["slots"].append({"index": i, "model": model, "w4": w4, "hdr": hdr, "params": params})
    return tone


def main():
    b = open(sys.argv[1], "rb").read()
    t = parse(b)
    names = model_names()
    print("name %r   w20=%#010x w24=%#010x" % (t["name"], t["w20"], t["w24"]))
    for s in t["slots"]:
        h = s["hdr"]
        print("slot %2d %-6s model %#010x %-22s pos=%#010x %s%s%s  hdr=%s" % (
            s["index"], SLOT_ROLE[s["index"]], s["model"], names.get(s["model"], ""), s["w4"],
            "on " if h[0] else "off", " fs%d" % h[4] if h[4] else "", " sync=%d" % h[1] if h[1] else "",
            h.hex(" ")))
        count = s["hdr"][7]
        for k, p in enumerate(s["params"]):
            live = k < count
            if not live and "--all" not in sys.argv:
                continue                      # beyond hdr[7]: leftovers from earlier models
            f, iv = p["f"], p["i"]
            isf = all(v == 0 or 1e-6 < abs(x) < 1e6 for v, x in zip(iv, f))
            vals = ("%8.4f %8.4f %8.4f" % f) if isf else ("%08x %08x %08x" % iv)
            ctl = p["flags"][0]
            print("      param %#010x  value/heel/toe %s  %s%s" % (
                p["id"], vals, "EXP-%d" % ctl if ctl else "", "" if live else "  (stale)"))
    if "--raw" in sys.argv:
        from macho import hexdump
        hexdump(t["tail"], SLOTS_OFF + NSLOTS * SLOT_SIZE)


if __name__ == "__main__":
    main()
