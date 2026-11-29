#!/usr/bin/env python3
"""Build ui/catalog.json from the protocol tables in devices/hd500/tables/.

One file with everything a UI or decoder needs: FX categories/models/parameters
(with display ranges and menu options), amps, cabs, mics, system parameters,
input options. Regenerate after any table changes.
"""
import json
import os

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
P = os.path.join(ROOT, "devices", "hd500", "tables")
CATEGORY = {  # table name -> (short label used by the Line 6 editor, full label)
    "DynamicsModels": ("Dyn", "Dynamics"), "DistortionModels": ("Dist", "Distortion"),
    "ModulationModels": ("Mod", "Modulation"), "FilterModels": ("Filter", "Filter"),
    "PitchModels": ("Pitch", "Pitch"), "EQModels": ("Pre+EQ", "Preamp + EQ"),
    "DelayModels": ("Delay", "Delay"), "ReverbModels": ("Reverb", "Reverb"),
    "VolumeModels": ("VolPan", "Volume / Pan"), "WahModels": ("Wah", "Wah"), "FXLoopModels": ("FX Loop", "FX Loop"),
}
UNIT = {"Percent": "%", "BPM": "BPM", "dB_10ths": "dB", "dB": "dB", "Hz": "Hz", "Hz_10ths": "Hz", "Hz_10ths_NS": "Hz",
        "ms": "ms", "HeelToe": "st", "Pan": "", "FXPan": "", "kHz_10ths_Off": "Hz", "Key": "", "Scale": "", "SmartHarmonyShift": ""}
DECIMALS = {"dB_10ths": 1, "Hz_10ths": 1, "Hz_10ths_NS": 1, "BPM": 1}


def rows(name):
    return [ln.split("\t") for ln in open(os.path.join(P, name)).read().splitlines() if ln.strip()]


def build():
    formats = {}
    for c in rows("display-formats.tsv")[1:]:
        lo, hi = (c[6], c[7]) if c[6] else (c[3], c[4])
        formats[c[0]] = {"lo": float(lo), "hi": float(hi), "format": c[8], "unit": UNIT.get(c[8], ""),
                         "decimals": DECIMALS.get(c[8], 0)}
    menus = {}
    for c in rows("menu-types.tsv"):
        opts = []
        for item in c[2].split("; "):
            v, _, label = item.partition("=")
            if v not in ("None", "") and label != "%d":
                opts.append({"value": int(v), "label": label})
        # Menus with generated numeric items ("%d"): the item table only names the fixed entries.
        # Type 23 (Pattern Tremolo STEP): Mute, 1..16, Full, Skip = 19 items; stored presets hold only
        # multiples of 1/18 (2, 4, 6, 16, 17, 18 /18 seen), which fits index/(n-1).
        # Types 7 (Synth-O-Matic WAVE) and 19 (Seeker STEPS) have no fixed entries and stay plain 0..1 controls.
        if c[0] == "23":
            opts = [{"value": 0, "label": "Mute"}] + [{"value": i, "label": str(i)} for i in range(1, 17)] + \
                   [{"value": 17, "label": "Full"}, {"value": 18, "label": "Skip"}]
        menus[c[0]] = opts
    params = {}
    for c in rows("params-fx-units.tsv"):
        kind, vtype, code = c[3], int(c[7]), c[10]
        p = {"id": int(c[4], 16), "name": c[6], "kind": kind, "float": vtype == 1}
        if kind == "knob":
            p.update(formats.get(code, formats["default"]))
        else:
            p["options"] = menus.get(code, [])
            p["menu_type"] = int(code)
        m = params.setdefault(int(c[0], 16), {"dsp": float(c[2]), "params": []})
        m["params"].append(p)
    cats = {}
    for c in rows("models-fx.tsv"):
        short, full = CATEGORY[c[0]]
        cat = cats.setdefault(c[0], {"key": c[0].replace("Models", "").lower(), "short": short, "name": full, "models": []})
        mid = int(c[1], 16)
        cat["models"].append({"id": mid, "name": c[3], "dsp": params.get(mid, {}).get("dsp"),
                              "params": params.get(mid, {}).get("params", [])})
    amps, cabs, mics, bass_mics = [], [], [], []
    for c in rows("models-amp-cab-mic.tsv"):
        mid = int(c[1], 16)
        if c[0] == "AmpModels":
            amps.append({"id": mid, "name": c[3], "default_cab": int(c[4], 16) if len(c) > 4 and c[4] else None,
                         "default_mic": int(c[5]) if len(c) > 5 and c[5] else None})
        elif c[0] == "CabModels":
            cabs.append({"id": mid, "name": c[3]})
        elif c[0] == "MicModels":
            mics.append({"value": mid, "label": c[3]})
        elif c[0] == "MicModelsBass":
            bass_mics.append({"value": mid, "label": c[3]})
    sysparams = {}
    names = {int(c[0], 16): c[1] for c in rows("sysparam-names.tsv")[1:]}
    for c in rows("sysparams.tsv")[1:]:
        i = int(c[0], 16)
        sysparams[i] = {"offset": int(c[1], 16), "type": c[2], "name": names.get(i, "")}
    pct = formats["default"]
    return {
        "fx_categories": list(cats.values()),
        "amps": amps, "cabs": cabs, "mics": mics, "bass_mics": bass_mics,
        "amp_params": [dict(id=0x3F100000 + n, name=name, kind="knob", float=True, page=page, **pct) for n, name, page in [
            (3, "DRIVE", 1), (0, "BASS", 1), (1, "MID", 1), (2, "TREBLE", 1), (4, "PRESENCE", 1), (5, "CH VOL", 1),
            (0xB, "MASTER", 2), (8, "SAG", 2), (7, "HUM", 2), (9, "BIAS", 2), (0xA, "BIAS X", 2)]],
        "cab_params": [{"name": n, "sys_a": a, "sys_b": a + 1} for n, a in
                       [("LOW CUT", 0x57), ("RES LEVEL", 0x59), ("THUMP", 0x5B), ("DECAY", 0x5D)]],
        "tempo_sync": menus["4"],
        "inputs": {
            "source": [{"value": 1, "label": "Guitar"}] + [{"value": v, "label": l, "placeholder": True} for v, l in
                       [(2, "Mic"), (3, "Aux"), (5, "Guitar+Aux"), (6, "Guitar+Variax"), (7, "Guit+Aux+Varx"), (8, "Variax"), (9, "Variax Mags")]],
            "source2_extra": [{"value": 0, "label": "Same"}],
            "guitar_in_z": [{"value": i, "label": l} for i, l in enumerate(["Auto", "22K", "32K", "70K", "90K", "136K", "230K", "1M", "3.5M"])],
        },
        "sysparams": sysparams,
        "zones": [{"id": 0, "key": "pre", "name": "Pre"}, {"id": 1, "key": "a_pre", "name": "Path A, before amp"},
                  {"id": 2, "key": "b_pre", "name": "Path B, before amp"}, {"id": 3, "key": "a_post", "name": "Path A, after amp"},
                  {"id": 4, "key": "b_post", "name": "Path B, after amp"}, {"id": 5, "key": "post", "name": "Post"}],
        "amp_positions": {"0": "paths", "5": "pre", "7": "post"},
        "footswitches": {str(i): "FS%d" % i for i in range(1, 9)},
    }


if __name__ == "__main__":
    cat = build()
    out = os.path.join(ROOT, "ui", "catalog.json")
    json.dump(cat, open(out, "w"), separators=(",", ":"))
    print("wrote", os.path.relpath(out, ROOT), os.path.getsize(out), "bytes;",
          sum(len(c["models"]) for c in cat["fx_categories"]), "fx models,", len(cat["amps"]), "amps,", len(cat["cabs"]), "cabs")
