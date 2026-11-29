#!/usr/bin/env python3
"""Decode SetMenuPropertiesFromType: menu-type code -> list of (value, label).

usage: research/tools/dump_menus.py [DISASM.txt]
"""
import os
import re
import struct
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from macho import MachO
from dump_models import lang_group, fourcc

_groups = {}


def lang(group, sid):
    g, i = fourcc(group), fourcc(sid)
    if g not in _groups:
        try:
            _groups[g] = lang_group(g)
        except Exception:
            _groups[g] = {}
    return _groups[g].get(i, "<%s/%s>" % (g, i))

# The editor's disassembly:  otool -tV "<editor binary>" | c++filt > disasm.txt   (not in the repository)
SCRATCH = os.environ.get("PODHD_DISASM", "disasm.txt")
BINARY = "/Applications/Line6/POD HD500 Edit.app/Contents/MacOS/POD HD500 Edit"
FUNC = "SetMenuPropertiesFromType("
lines, started = [], False
for ln in open(sys.argv[1] if len(sys.argv) > 1 else SCRATCH, errors="replace"):
    if not started:
        started = ln.startswith(FUNC)
        continue
    if ln[:1] not in "0123456789abcdef":
        break
    p = ln.rstrip("\n").split("\t")
    lines.append((int(p[0], 16), p[1], p[2] if len(p) > 2 else ""))
idx = {a: i for i, (a, _, _) in enumerate(lines)}
m = MachO(BINARY)

count = default = table = None
for i, (a, op, args) in enumerate(lines[:60]):
    if op == "cmpl" and args.endswith("%ebx") and count is None:
        count = int(args.split(",")[0][1:], 16) + 1
    if op == "ja" and count is not None and default is None:
        default = int(args, 16)
    if op == "leaq" and "(%rip), %rax" in args and count is not None and table is None:
        table = lines[i + 1][0] + int(args.split("(")[0], 16)

for k in range(count):
    addr = table + struct.unpack("<i", m.read(table + 4 * k, 4))[0]
    i, steps, items, lit, ecx, edx, other = idx[addr], 0, [], None, None, 0, []
    while steps < 1500:
        a, op, args = lines[i]
        steps += 1
        if op == "leaq" and "literal pool for:" in args:
            lit = args.split('literal pool for: ')[1].strip().strip('"')
        elif op == "movl" and args.endswith("%ecx") and args.startswith("$"):
            ecx = int(args.split(",")[0][1:], 16)
        elif op == "movl" and args.endswith("%edx") and args.startswith("$"):
            edx = int(args.split(",")[0][1:], 16)
        elif op == "xorl" and args == "%ecx, %ecx":
            ecx = 0
        elif op == "callq":
            callee = args.split("## ")[-1].split("(")[0] if "##" in args else args
            if callee.endswith("L6StringManager::GetString"):
                lit = lang(edx, ecx)
            elif callee.endswith("InsertItem"):
                items.append((ecx, lit))
                lit = None
            elif "L6String" not in callee and "stack_chk" not in callee:
                other.append(callee.split("::")[-1])
        elif op == "jmp":
            t = int(args, 16)
            if t >= default or t not in idx:
                break
            i = idx[t]
            continue
        elif op == "retq":
            break
        i += 1
    label = "; ".join("%s=%s" % (v, s) for v, s in items)
    print("%d\t%d\t%s%s" % (k + 1, len(items), label, "\t(generated numeric items)" if any("sprintf" in o for o in other) else ""))
