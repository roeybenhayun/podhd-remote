#!/usr/bin/env python3
"""Export the raw preset backup as a named, human-readable library.

Reads   research/captures/backup/setlistS-presetPP.bin  (4096 bytes each, as read from the device)
        setlist names from a probe capture (GetSetlistName replies)
Writes  presets/<N - Setlist name>/<01A Preset name>.bin   exact device bytes
        presets/<N - Setlist name>/<01A Preset name>.json  decoded: signal path, blocks, values
        devices/hd500/presets/index.tsv, devices/hd500/presets/index.json, devices/hd500/presets/signal-paths.txt

usage: research/tools/export_presets.py [CAPTURE.jsonl(.gz)]
"""
import glob
import gzip
import hashlib
import json
import os
import re
import shutil
import struct
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))
from devices.hd500 import patch

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
SRC = os.path.join(ROOT, "captures", "backup")
OUT = os.path.join(ROOT, "..", "devices", "hd500", "presets")
capture = sys.argv[1] if len(sys.argv) > 1 else os.path.join(ROOT, "captures", "03-receive-all.jsonl.gz")


def setlist_names(path):
    names = {}
    op = gzip.open if path.endswith(".gz") else open
    for line in op(path, "rt"):
        try:
            r = json.loads(line)
        except ValueError:
            continue
        if r.get("dir") == "recv" and r.get("op") == 0x29:
            names[r["args"][0]] = struct.pack("<4I", *r["args"][1:5]).decode("latin1").rstrip()
    return names


def safe(name):
    return re.sub(r"\s+", " ", re.sub(r'[/\\:*?"<>|`]', "-", name)).strip() or "unnamed"


def slot_label(p):
    return "%02d%s" % (p // 4 + 1, "ABCD"[p % 4])


names = setlist_names(capture)
if os.path.isdir(OUT):
    shutil.rmtree(OUT)
os.makedirs(OUT)
index, lines = [], []
for sl in range(8):
    sl_name = names.get(sl, "Setlist %d" % (sl + 1))
    d = os.path.join(OUT, "%d - %s" % (sl + 1, safe(sl_name)))
    os.makedirs(d)
    lines.append("\n=== Setlist %d: %s ===" % (sl + 1, sl_name))
    for p in range(64):
        raw = open(os.path.join(SRC, "setlist%d-preset%02d.bin" % (sl, p)), "rb").read()
        dec = patch.decode(raw)
        base = "%s %s" % (slot_label(p), safe(dec["name"]))
        open(os.path.join(d, base + ".bin"), "wb").write(raw)
        dec_out = dict(setlist=sl, setlist_name=sl_name, preset=p, slot=slot_label(p), **dec)
        json.dump(dec_out, open(os.path.join(d, base + ".json"), "w"), indent=1)
        rel = os.path.relpath(os.path.join(d, base), OUT)
        index.append({"setlist": sl, "setlist_name": sl_name, "preset": p, "slot": slot_label(p), "name": dec["name"],
                      "device_index": "0x%08x" % ((sl << 16) | p), "file": rel + ".bin", "decoded": rel + ".json",
                      "sha256": hashlib.sha256(raw).hexdigest(), "path": dec["path_text"]})
        lines.append("%s  %-16s  %s" % (slot_label(p), dec["name"], dec["path_text"]))
json.dump({"setlists": [names.get(i, "") for i in range(8)], "presets": index}, open(os.path.join(OUT, "index.json"), "w"), indent=1)
with open(os.path.join(OUT, "index.tsv"), "w") as f:
    f.write("setlist\tsetlist_name\tslot\tpreset_index\tname\tdevice_index\tfile\tsha256\tsignal_path\n")
    for e in index:
        f.write("\t".join([str(e["setlist"] + 1), e["setlist_name"], e["slot"], str(e["preset"]), e["name"], e["device_index"],
                           e["file"], e["sha256"], e["path"]]) + "\n")
open(os.path.join(OUT, "signal-paths.txt"), "w").write("\n".join(lines).lstrip() + "\n")
print("exported %d presets in %d setlists to presets/" % (len(index), 8))
