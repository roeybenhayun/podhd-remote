#!/usr/bin/env python3
"""Dump the amp / cab / mic model tables (96-byte records) from the editor binary.

Record: id, id2 (same as id except for model-pack amps), pack, FourCC, 0,
image id, default cab id, default mic index, 7 default floats, 8 parameter
FourCCs, flag.   Output TSV: table, id, fourcc, name, default_cab, default_mic, params
"""
import os
import struct
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import dump_models  # noqa: E402
from macho import MachO  # noqa: E402

REC = 96


def table(m, sym):
    a = m.sym(sym)
    while True:
        r = m.read(a, REC)
        w = struct.unpack("<8I", r[:32])
        if w[0] == 0x7FFFFFFF:
            return
        if w[3] == 0:  # ran off the end of a table without terminator
            return
        yield {"id": w[0], "id2": w[1], "pack": w[2], "cc": dump_models.fourcc(w[3]), "cab": w[6], "mic": w[7],
               "defaults": struct.unpack("<7f", r[32:60]),
               "params": [dump_models.fourcc(x) for x in struct.unpack("<8I", r[60:92]) if x]}
        a += REC


if __name__ == "__main__":
    m = MachO()
    mdl = dump_models.lang_group("MDLS")
    for sym in ("AmpModels", "CabModels", "MicModels", "MicModelsBass"):
        for e in table(m, sym):
            cab = "" if e["cab"] == 0x7FFFFFFF else "0x%08x" % e["cab"]
            mic = "" if e["mic"] == 0x7FFFFFFF else str(e["mic"])
            print("\t".join([sym, "0x%08x" % e["id"], e["cc"], mdl.get(e["cc"], "?"), cab, mic, " ".join(e["params"])]))
