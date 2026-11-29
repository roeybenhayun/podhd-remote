#!/usr/bin/env python3
"""Decode research/notes/live/FXModels.bin (dumped from the running editor with
research/tools/dump_live.py) into a per-model parameter table.

Record (0x31C bytes) = 0x50 header + 6 knob records (0x4C) + 5 menu records (0x34).
Output TSV: model_id, model, dsp_load, kind, param_id, fourcc, name, w1..w4
"""
import os
import struct
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import dump_models  # noqa: E402
from macho import MachO  # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__))
REC, HDR, KNOB, NKNOB, MENU, NMENU = 0x31C, 0x50, 0x4C, 6, 0x34, 5


def records(path=os.path.join(HERE, "..", "notes", "live", "FXModels.bin")):
    b = open(path, "rb").read()
    for r in range(len(b) // REC):
        rec = b[r * REC:(r + 1) * REC]
        mid, = struct.unpack_from("<I", rec, 0)
        if mid == 0:
            continue
        load, = struct.unpack_from("<f", rec, 4)
        params = []
        for k in range(NKNOB):
            o = HDR + k * KNOB
            w = struct.unpack_from("<19I", rec, o)
            if w[0]:
                params.append(("knob", w[0], w[15], w[1:5]))
        for k in range(NMENU):
            o = HDR + NKNOB * KNOB + k * MENU
            w = struct.unpack_from("<13I", rec, o)
            if w[0]:
                params.append(("menu", w[0], w[12], w[1:5]))
        yield mid, load, params


if __name__ == "__main__":
    m = MachO()
    mdl, prm = dump_models.lang_group("MDLS"), dump_models.lang_group("PRMS")
    id2cc = {mid: dump_models.fourcc(cc) for t in dump_models.FX_TABLES for cc, mid in dump_models.fx_table(m, t)}
    for mid, load, params in records():
        name = mdl.get(id2cc.get(mid, ""), "?").replace("&amp;", "&")
        for kind, pid, cc, w in params:
            fcc = dump_models.fourcc(cc)
            print("\t".join(["0x%08x" % mid, name, "%.4f" % load, kind, "0x%08x" % pid, fcc,
                             prm.get(fcc, "?")] + [str(x) for x in w]))
