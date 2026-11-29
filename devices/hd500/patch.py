#!/usr/bin/env python3
"""Decode a 0x1000-byte POD HD500 patch into a readable structure (and JSON).

usage:
  devices/hd500/patch.py FILE.bin            print the signal path and settings
  devices/hd500/patch.py FILE.bin --json     full decoded structure as JSON

Needs ui/catalog.json (tools/build_catalog.py).
Layout reference: devices/hd500/README.md.
"""
import json
import os
import struct
import sys

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..")
SLOT_OFF, SLOT_SIZE, NPARAMS, PARAM_SIZE = 0x28, 0x100, 12, 20
# patch-buffer order of the 12 blocks, and the slot id used in messages
BUFFER_ROLES = ["amp_a", "amp_b", "cab_a", "cab_b"] + ["fx%d" % i for i in range(1, 9)]
MSG_SLOT = [0, 2, 1, 3, 4, 5, 6, 7, 8, 9, 10, 11]
ZONES = ["pre", "a_pre", "b_pre", "a_post", "b_post", "post"]
AMP_POSITION = {0: "paths", 5: "pre", 7: "post"}

_catalog = None


def catalog():
    global _catalog
    if _catalog is None:
        c = json.load(open(os.path.join(ROOT, "ui", "catalog.json")))
        c["_fx"] = {m["id"]: dict(m, category=cat["name"], category_key=cat["key"])
                    for cat in c["fx_categories"] for m in cat["models"]}
        c["_amp"] = {a["id"]: a for a in c["amps"]}
        c["_cab"] = {a["id"]: a for a in c["cabs"]}
        c["_sys"] = {int(k): v for k, v in c["sysparams"].items()}
        _catalog = c
    return _catalog


def fmt_value(p, raw):
    """Display string for a knob/menu parameter description `p` and raw wire value."""
    if p.get("kind") == "menu":
        opts = p.get("options") or []
        if not opts:
            return str(raw)
        if p.get("float"):
            idx = int(round(raw * (len(opts) - 1)))
            return opts[max(0, min(idx, len(opts) - 1))]["label"]
        for o in opts:
            if o["value"] == int(raw):
                return o["label"]
        return str(int(raw))
    v = p["lo"] + raw * (p["hi"] - p["lo"])
    f = p.get("format", "Percent")
    if f in ("Pan", "FXPan"):
        return "Center" if abs(v) < 0.5 else "%d%%%s" % (round(abs(v)), "L" if v < 0 else "R")
    if f == "kHz_10ths_Off":
        return "Off" if raw >= 1.0 else "%.1f kHz" % (v / 1000.0)
    text = ("%." + str(p.get("decimals", 0)) + "f") % v
    return (text + " " + p["unit"]).strip() if p.get("unit") != "%" else text + "%"


def is_empty(model):
    return (model & 0xFFFF) == 0xFFFF


def read_sys(b, pid):
    s = catalog()["_sys"][pid]
    return struct.unpack_from("<f", b, s["offset"])[0] if s["type"] == "float" else b[s["offset"]]


def _label(options, value):
    for o in options:
        if o["value"] == value:
            return o["label"]
    return "(%d)" % value


def _slot(b, i):
    o = SLOT_OFF + i * SLOT_SIZE
    model, pos = struct.unpack_from("<II", b, o)
    hdr = b[o + 8:o + 16]
    params = []
    for k in range(min(hdr[7], NPARAMS)):
        po = o + 16 + k * PARAM_SIZE
        pid, = struct.unpack_from("<I", b, po)
        params.append({"id": pid, "raw_f": struct.unpack_from("<3f", b, po + 4), "raw_i": struct.unpack_from("<I", b, po + 4)[0],
                       "controller": b[po + 16]})
    return {"model": model, "pos": pos, "hdr": hdr, "params": params}


def decode(b):
    assert len(b) == 0x1000, len(b)
    cat = catalog()
    slots = [_slot(b, i) for i in range(12)]
    out = {"name": b[:32].split(b"\0")[0].decode("latin1").rstrip(), "tempo_bpm": round(read_sys(b, 0x17), 2)}

    inp = cat["inputs"]
    out["inputs"] = {
        "input1": {"value": read_sys(b, 0x36), "label": _label(inp["source"], read_sys(b, 0x36))},
        "input2": {"value": read_sys(b, 0x37), "label": _label(inp["source2_extra"] + inp["source"], read_sys(b, 0x37))},
        "guitar_in_z": {"value": read_sys(b, 0x55), "label": _label(inp["guitar_in_z"], read_sys(b, 0x55))},
    }
    out["mixer"] = {p: {"level_db": round(read_sys(b, lvl), 2), "pan": round(read_sys(b, pan), 3)}
                    for p, lvl, pan in (("a", 0x2C, 0x2E), ("b", 0x2D, 0x2F))}

    amps = []
    for n, (ai, ci) in enumerate(((0, 2), (1, 3))):
        s, c = slots[ai], slots[ci]
        a = {"path": "AB"[n], "slot": MSG_SLOT[ai], "model_id": s["model"], "empty": is_empty(s["model"]),
             "name": "(none)" if is_empty(s["model"]) else cat["_amp"].get(s["model"], {}).get("name", "0x%08x" % s["model"]),
             "enabled": bool(s["hdr"][0]), "params": []}
        byid = {p["id"]: p for p in s["params"]}
        for ap in cat["amp_params"]:
            if ap["id"] in byid:
                raw = byid[ap["id"]]["raw_f"][0]
                a["params"].append({"id": ap["id"], "name": ap["name"], "raw": round(raw, 4), "display": fmt_value(ap, raw)})
        mic = read_sys(b, 0x34 + n)
        a["cab"] = {"slot": MSG_SLOT[ci], "model_id": c["model"],
                    "name": cat["_cab"].get(c["model"], {}).get("name", "(none)" if is_empty(c["model"]) else "0x%08x" % c["model"]),
                    "mic": {"value": mic, "label": _label(cat["mics"], mic)},
                    "er": round(read_sys(b, 0x32 + n), 4),
                    "params": [{"name": cp["name"], "sys_id": cp["sys_a"] + n, "raw": round(read_sys(b, cp["sys_a"] + n), 4)}
                               for cp in cat["cab_params"]]}
        amps.append(a)
    out["amps"] = amps
    out["amp_position"] = AMP_POSITION.get(slots[0]["pos"] & 0xFFFF, "unknown(%d)" % (slots[0]["pos"] & 0xFFFF))

    fx = []
    for i in range(4, 12):
        s = slots[i]
        m = cat["_fx"].get(s["model"])
        zone = (s["pos"] >> 16) & 0xFF
        e = {"fx": i - 3, "slot": MSG_SLOT[i], "model_id": s["model"], "empty": is_empty(s["model"]),
             "name": "(empty)" if is_empty(s["model"]) else (m["name"] if m else "0x%08x" % s["model"]),
             "category": m["category"] if m else None, "category_key": m["category_key"] if m else None,
             "enabled": bool(s["hdr"][0]), "zone": ZONES[zone] if zone < len(ZONES) else "zone%d" % zone,
             "order": s["pos"] & 0xFFFF, "footswitch": ("FS%d" % s["hdr"][4]) if 1 <= s["hdr"][4] <= 8 else
             ("EXP toe switch" if s["hdr"][4] == 9 else None), "tempo_sync": s["hdr"][1], "params": []}
        if e["tempo_sync"]:
            e["tempo_sync_label"] = _label(cat["tempo_sync"], e["tempo_sync"])
        defs = {p["id"]: p for p in (m["params"] if m else [])}
        if not e["empty"]:
            for p in s["params"]:
                d = defs.get(p["id"])
                isf = d["float"] if d else True
                raw = p["raw_f"][0] if isf else p["raw_i"]
                item = {"id": p["id"], "name": d["name"] if d else "0x%08x" % p["id"], "kind": d["kind"] if d else "knob",
                        "raw": round(raw, 4) if isf else raw, "display": fmt_value(d, raw) if d else "%.3f" % raw}
                if p["controller"]:
                    item.update(controller="EXP-%d" % p["controller"], heel=round(p["raw_f"][1], 4), toe=round(p["raw_f"][2], 4))
                e["params"].append(item)
        fx.append(e)
    out["fx"] = fx

    def chain(zone):
        return [f["fx"] for f in sorted((f for f in fx if f["zone"] == zone and not f["empty"]), key=lambda f: f["order"])]

    out["path"] = {z: chain(z) for z in ZONES}
    out["path_text"] = path_text(out)
    return out


def path_text(d):
    """One-line signal path, left to right, e.g. 'Tube Comp > [Amp A: Super O] > Mixer > Delay'."""
    fx = {f["fx"]: f for f in d["fx"]}

    def names(zone):
        return ["%s%s" % (fx[n]["name"], "" if fx[n]["enabled"] else " (off)") for n in d["path"][zone]]

    def amp(n):
        a = d["amps"][n]
        return [] if a["empty"] else ["[Amp %s: %s%s + %s]" % (a["path"], a["name"], "" if a["enabled"] else " (off)", a["cab"]["name"])]

    pos = d["amp_position"]
    parts = names("pre")
    if pos == "pre":
        parts += amp(0)
    a = names("a_pre") + (amp(0) if pos == "paths" else []) + names("a_post")
    b = names("b_pre") + (amp(1) if pos == "paths" else []) + names("b_post")
    if a or b:
        parts.append("{ A: %s | B: %s }" % (" > ".join(a) or "-", " > ".join(b) or "-"))
    parts.append("Mixer")
    if pos == "post":
        parts += amp(0)
    parts += names("post")
    return " > ".join(parts)


if __name__ == "__main__":
    d = decode(open(sys.argv[1], "rb").read())
    if "--json" in sys.argv:
        print(json.dumps(d, indent=1))
    else:
        print("%s   tempo %.1f BPM   input %s / %s, in-Z %s" % (d["name"], d["tempo_bpm"], d["inputs"]["input1"]["label"],
                                                                d["inputs"]["input2"]["label"], d["inputs"]["guitar_in_z"]["label"]))
        print("path:", d["path_text"])
        for a in d["amps"]:
            if not a["empty"]:
                print("  amp %s %-20s %s  cab %s, mic %s" % (a["path"], a["name"], " ".join("%s %s" % (p["name"], p["display"]) for p in a["params"][:6]),
                                                             a["cab"]["name"], a["cab"]["mic"]["label"]))
        for f in d["fx"]:
            if not f["empty"]:
                print("  fx%d %-6s %-18s %-3s %-5s %s" % (f["fx"], f["zone"], f["name"], "on" if f["enabled"] else "off", f["footswitch"] or "",
                                                         "  ".join("%s %s" % (p["name"], p["display"]) for p in f["params"])))
        print("  mixer A %.1f dB pan %+.2f | B %.1f dB pan %+.2f" % (d["mixer"]["a"]["level_db"], d["mixer"]["a"]["pan"],
                                                                     d["mixer"]["b"]["level_db"], d["mixer"]["b"]["pan"]))


# ---------------------------------------------------------------------------
# Editing a patch buffer in place (bytearray). Used by the app's local mirror
# of the edit buffer and by the offline simulator. `slot` is the message slot
# id (0 amp A, 1 cab A, 2 amp B, 3 cab B, 4..11 FX 1..8).
# ---------------------------------------------------------------------------
BUF_INDEX = {s: i for i, s in enumerate(MSG_SLOT)}
EMPTY_FX = 0x020DFFFF


def _so(slot):
    return SLOT_OFF + BUF_INDEX[slot] * SLOT_SIZE


def set_enabled(buf, slot, on):
    buf[_so(slot) + 8] = 1 if on else 0


def _param_off(buf, slot, pid):
    o = _so(slot)
    for k in range(min(buf[o + 15], NPARAMS)):
        po = o + 16 + k * PARAM_SIZE
        if struct.unpack_from("<I", buf, po)[0] == pid:
            return po
    return None


def set_param(buf, slot, pid, value, is_float=True, field=0):
    """field 0 = value, 1 = heel, 2 = toe. Returns False if the slot has no such parameter."""
    po = _param_off(buf, slot, pid)
    if po is None:
        return False
    struct.pack_into("<f" if is_float else "<I", buf, po + 4 + 4 * field, value)
    if field == 0 and is_float and buf[po + 16] == 0:      # no pedal assigned: heel/toe follow the value
        struct.pack_into("<ff", buf, po + 8, value, value)
    return True


def set_controller(buf, slot, pid, controller):
    po = _param_off(buf, slot, pid)
    if po is None:
        return False
    buf[po + 16] = controller
    return True


def set_sys(buf, pid, value):
    s = catalog()["_sys"][pid]
    if s["type"] == "float":
        struct.pack_into("<f", buf, s["offset"], float(value))
    else:
        buf[s["offset"]] = int(value) & 0xFF


def set_tempo_sync(buf, slot, note):
    buf[_so(slot) + 9] = note


def set_footswitch(buf, slot, fs):
    """fs: 0 none, 1..8 FS1..FS8, 9 expression-pedal toe switch."""
    buf[_so(slot) + 12] = fs


def set_name(buf, name):
    buf[0:32] = name.encode("latin1", "replace")[:16].ljust(16, b" ") + bytes(16)


def set_model(buf, slot, model):
    """Replace the model in a slot. Parameters get neutral values; the real device
    applies its own defaults, so re-read the buffer after sending LoadModel."""
    o = _so(slot)
    struct.pack_into("<I", buf, o, model)
    cat = catalog()
    if slot >= 4:
        m = cat["_fx"].get(model)
        plist = [(p["id"], 0.5 if p["float"] else 0, p["float"]) for p in (m["params"] if m else [])]
        buf[o + 9] = 0
    elif slot in (0, 2):
        plist = [(p["id"], 0.5, True) for p in cat["amp_params"]]
    else:
        return
    buf[o + 8] = 0 if is_empty(model) else 1
    buf[o + 15] = len(plist)
    for k in range(NPARAMS):
        po = o + 16 + k * PARAM_SIZE
        buf[po:po + PARAM_SIZE] = bytes(PARAM_SIZE)
        if k < len(plist):
            pid, v, isf = plist[k]
            struct.pack_into("<I", buf, po, pid)
            if isf:
                struct.pack_into("<3f", buf, po + 4, v, v, v)
            else:
                struct.pack_into("<I", buf, po + 4, v)


def fx_layout(buf):
    """{zone_key: [fx numbers in order]} including empty slots."""
    items = []
    for n in range(1, 9):
        pos, = struct.unpack_from("<I", buf, _so(n + 3) + 4)
        items.append(((pos >> 16) & 0xFF, pos & 0xFFFF, n))
    return {z: [n for zone, order, n in sorted(items) if zone == i] for i, z in enumerate(ZONES)}


def move_fx(buf, fx, zone, index):
    """Move FX block `fx` (1..8) to `zone` (key from ZONES) at position `index` within it.
    Order numbers are re-issued 0..7 across zones (pre, A pre, B pre, A post, B post, post)."""
    layout = fx_layout(buf)
    for z in layout:
        if fx in layout[z]:
            layout[z].remove(fx)
    layout[zone].insert(max(0, min(index, len(layout[zone]))), fx)
    order = 0
    for zi, z in enumerate(ZONES):
        for n in layout[z]:
            struct.pack_into("<I", buf, _so(n + 3) + 4, (5 << 24) | (zi << 16) | order)
            order += 1


def set_amp_position(buf, position):
    """position: 'pre', 'paths' or 'post' (amp A and its cab; amp B always sits in path B)."""
    low = {v: k for k, v in AMP_POSITION.items()}[position]
    struct.pack_into("<I", buf, _so(0) + 4, (5 << 24) | (7 << 16) | low)
    struct.pack_into("<I", buf, _so(1) + 4, (5 << 24) | (7 << 16) | (3 if low == 0 else low + 1))
