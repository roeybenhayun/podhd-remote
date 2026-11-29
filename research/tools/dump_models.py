#!/usr/bin/env python3
"""Dump the FX model tables ({FourCC, model id} pairs) from the editor binary,
joined with English names from PODX4Edit.lang (group MDLS).

Output: tab-separated  table, model_id, fourcc, name
"""
import os
import re
import struct
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from macho import MachO  # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__))
LANG = os.path.join(HERE, "..", "notes", "static", "PODX4Edit.lang")

FX_TABLES = ["DynamicsModels", "DistortionModels", "ModulationModels", "FilterModels", "PitchModels",
             "EQModels", "DelayModels", "ReverbModels", "VolumeModels", "WahModels", "FXLoopModels"]


def lang_group(group):
    txt = open(LANG, encoding="utf-8-sig").read()
    body = re.search(r'<L6StringGroup ID="%s">(.*?)</L6StringGroup>' % group, txt, re.S).group(1)
    return dict(re.findall(r'<L6StringEntry ID="([^"]{4})" eng="([^"]*)"', body))


def fourcc(v):
    return struct.pack(">I", v).decode("latin1")


def fx_table(m, name):
    a = m.sym(name)
    while True:
        cc, mid = struct.unpack("<II", m.read(a, 8))
        if mid == 0x7FFFFFFF:
            return
        yield cc, mid
        a += 8


if __name__ == "__main__":
    m = MachO()
    names = lang_group("MDLS")
    for t in FX_TABLES:
        for cc, mid in fx_table(m, t):
            print("%s\t0x%08x\t%s\t%s" % (t, mid, fourcc(cc), names.get(fourcc(cc), "?")))
