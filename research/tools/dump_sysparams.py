#!/usr/bin/env python3
"""Decode L6X4E_Patch::SetSysParam: system-parameter id -> patch-buffer offset and type.

usage: research/tools/dump_sysparams.py [PATCH.bin]   (with a patch: also print current values)
"""
import os
import re
import struct
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from macho import MachO

# The editor's disassembly:  otool -tV "<editor binary>" | c++filt > disasm.txt   (not in the repository)
SCRATCH = os.environ.get("PODHD_DISASM", "disasm.txt")
BINARY = "/Applications/Line6/POD HD500 Edit.app/Contents/MacOS/POD HD500 Edit"
FUNC = "L6X4E_Patch::SetSysParam(unsigned int, _L6VALUE32EX)"
KIND = {"movb": "u8", "movw": "u16", "movl": "u32", "movss": "float"}


def table():
    lines, started = [], False
    for ln in open(SCRATCH, errors="replace"):
        if not started:
            started = ln.startswith(FUNC)
            continue
        if ln[:1] not in "0123456789abcdef":
            break
        p = ln.rstrip("\n").split("\t")
        lines.append((int(p[0], 16), p[1], p[2] if len(p) > 2 else ""))
    idx = {a: i for i, (a, _, _) in enumerate(lines)}
    m = MachO(BINARY)
    count = jt = None
    for i, (a, op, args) in enumerate(lines[:20]):
        if op == "cmpl" and count is None:
            count = int(args.split(",")[0][1:], 16) + 1
        if op == "leaq" and "(%rip), %rdx" in args:
            jt = lines[i + 1][0] + int(args.split("(")[0], 16)
    out = {}
    for k in range(count):
        addr = jt + struct.unpack("<i", m.read(jt + 4 * k, 4))[0]
        i = idx.get(addr)
        for a, op, args in lines[i:i + 4] if i is not None else []:
            mm = re.search(r", 0x([0-9a-f]+)\(%rdi\)$", args)
            if op in KIND and mm:
                out[k] = (int(mm.group(1), 16), KIND[op])
                break
    return out


if __name__ == "__main__":
    patch = open(sys.argv[1], "rb").read() if len(sys.argv) > 1 else None
    names = {}
    npath = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "devices", "hd500", "tables", "sysparam-names.tsv")
    if os.path.exists(npath):
        for ln in open(npath):
            p = ln.rstrip("\n").split("\t")
            if len(p) >= 2 and p[0].startswith("0x"):
                names[int(p[0], 16)] = p[1]
    print("id\toffset\ttype\tname" + ("\tvalue" if patch else ""))
    for k, (off, kind) in sorted(table().items()):
        row = ["0x%02x" % k, "0x%03x" % off, kind, names.get(k, "")]
        if patch:
            row.append("%.4g" % struct.unpack_from("<f", patch, off)[0] if kind == "float" else str(patch[off]))
        print("\t".join(row))
