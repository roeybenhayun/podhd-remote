#!/usr/bin/env python3
"""Add a human-readable range/unit column to devices/hd500/tables/params-fx.tsv.

Knobs: last type word is a display code -> devices/hd500/tables/display-formats.tsv
       (display = lo + raw * (hi - lo), raw is the 0..1 float on the wire).
Menus: last type word is a menu type -> devices/hd500/tables/menu-types.tsv.
Writes devices/hd500/tables/params-fx-units.tsv.
"""
import os

P = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "devices", "hd500", "tables")
UNIT = {"Percent": "%", "BPM": "BPM", "dB_10ths": "dB", "dB": "dB", "Hz": "Hz", "Hz_10ths": "Hz", "Hz_10ths_NS": "Hz",
        "ms": "ms", "HeelToe": "semitones", "Pan": "pan", "FXPan": "pan (L100..R100)", "kHz_10ths_Off": "Hz (top = Off)",
        "Key": "key", "Scale": "scale", "SmartHarmonyShift": "scale steps"}
fmt = {}
for ln in open(os.path.join(P, "display-formats.tsv")).read().splitlines()[1:]:
    c = ln.split("\t")
    fmt[c[0]] = c
menus = {}
for ln in open(os.path.join(P, "menu-types.tsv")).read().splitlines():
    c = ln.split("\t")
    menus[c[0]] = c[2] + (" " + c[3] if len(c) > 3 else "")
out = []
for ln in open(os.path.join(P, "params-fx.tsv")).read().splitlines():
    c = ln.split("\t")
    kind, vtype, code = c[3], c[7], c[10]
    if kind == "knob":
        f = fmt.get(code, fmt["default"])
        lo, hi = (f[6], f[7]) if f[6] else (f[3], f[4])
        desc = "%s..%s %s" % (lo, hi, UNIT.get(f[8], f[8]))
    else:
        desc = "menu: " + menus.get(code, "?")
        desc += "  [sent as int]" if vtype == "0" else "  [sent as float index/(n-1); confirmed for 2-item menus]"
    out.append(ln + "\t" + desc)
open(os.path.join(P, "params-fx-units.tsv"), "w").write("\n".join(out) + "\n")
print(len(out), "rows")
