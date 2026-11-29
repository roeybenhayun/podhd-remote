#!/usr/bin/env python3
"""Decode SetKnobEditPropertiesFromType: display-format code -> value range, curves, formatter.

Walks the function's jump table in the otool disassembly and "executes" each
case just far enough to recover the arguments of SetValRange / SetParamCurve /
SetDisplayCurve / SetDisplayFormat for the knob widget.

usage: research/tools/dump_formats.py [DISASM.txt] [FUNCTION-PREFIX]
"""
import collections
import os
import re
import struct
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from macho import MachO

# The editor's disassembly:  otool -tV "<editor binary>" | c++filt > disasm.txt   (not in the repository)
SCRATCH = os.environ.get("PODHD_DISASM", "disasm.txt")
BINARY = "/Applications/Line6/POD HD500 Edit.app/Contents/MacOS/POD HD500 Edit"
disasm = sys.argv[1] if len(sys.argv) > 1 else SCRATCH
FUNC = sys.argv[2] if len(sys.argv) > 2 else "SetKnobEditPropertiesFromType("

lines, start = [], None
for ln in open(disasm, errors="replace"):
    if start is None:
        if ln.startswith(FUNC):
            start = True
        continue
    if ln[:1] not in "0123456789abcdef":
        break
    parts = ln.rstrip("\n").split("\t")
    lines.append((int(parts[0], 16), parts[1], parts[2] if len(parts) > 2 else ""))
addr_index = {a: i for i, (a, _, _) in enumerate(lines)}
m = MachO(BINARY)


def f32(addr):
    return struct.unpack("<f", m.read(addr, 4))[0]


# jump table: "addl $-N, %edx; cmpl $M, %edx; ja default; leaq T(%rip), %rax"
base = count = table = default = None
for i, (a, op, args) in enumerate(lines[:40]):
    if op == "addl" and args.endswith("%edx") and base is None:
        base = -int(args.split(",")[0][1:], 16) if args.startswith("$-") else int(args.split(",")[0][1:], 16)
        base = int(args.split(",")[0].replace("$-0x", ""), 16)
    if op == "cmpl" and count is None:
        count = int(args.split(",")[0][1:], 16) + 1
    if op == "ja" and default is None:
        default = int(args, 16)
    if op == "leaq" and "(%rip), %rax" in args and table is None:
        table = lines[i + 1][0] + int(args.split("(")[0], 16)
cases = {"default": default}
for k in range(count):
    off = struct.unpack("<i", m.read(table + 4 * k, 4))[0]
    cases[base + k] = table + off


def run(addr, limit=120):
    """Linear walk; returns list of (callee, esi, edx, xmm0, xmm1, rsi_symbol) for knob-widget calls."""
    reg = collections.defaultdict(lambda: None)
    out, i, steps, seen_fmt = [], addr_index[addr], 0, False
    while steps < limit and i < len(lines):
        a, op, args = lines[i]
        steps += 1
        nxt = lines[i + 1][0] if i + 1 < len(lines) else a
        if op == "movl" and args.startswith("$"):
            v, dst = args.split(", ")
            n = int(v[1:], 16) if not v.startswith("$-") else -int(v[2:], 16)
            reg[dst.lstrip("%")] = n - (1 << 32) if n >= 0x80000000 else n
        elif op == "xorl":
            reg[args.split(", ")[1].lstrip("%")] = 0
        elif op == "xorps":
            reg[args.split(", ")[1].lstrip("%")] = 0.0
        elif op == "movss" and "(%rip)" in args:
            src, dst = args.split(", ")
            reg[dst.lstrip("%")] = f32(nxt + int(src.split("(")[0], 16))
        elif op == "leaq" and "(%rip)" in args and "##" in args:
            dst = re.search(r"\(%rip\), %(\w+)", args).group(1)
            reg[dst] = args.split("## ")[1].split("(")[0]
        elif op in ("movq", "movaps", "movl") and re.match(r"^%\w+, %\w+$", args):
            src, dst = [x.lstrip("%") for x in args.split(", ")]
            reg[dst] = reg[src]
        elif op == "callq":
            callee = args.split("## ")[-1].split("(")[0] if "##" in args else args
            short = callee.split("::")[-1]
            if short in ("SetValRange", "SetParamCurve", "SetDisplayCurve", "SetDisplayFormat"):
                out.append((short, reg["esi"], reg["edx"], reg["xmm0"], reg["xmm1"], reg["rsi"]))
                if short == "SetDisplayFormat":
                    return out
        elif op == "jmp":
            i = addr_index[int(args, 16)]
            continue
        elif op in ("retq",):
            break
        i += 1
    return out


print("code\trange\tparam_curve\tparam_lo\tparam_hi\tdisplay_curve\tdisplay_lo\tdisplay_hi\tformat")
for code in sorted(cases, key=lambda c: (c == "default", c if c != "default" else 0)):
    row = {"range": "", "pc": ("", "", ""), "dc": ("", "", ""), "fmt": ""}
    for name, esi, edx, x0, x1, rsi in run(cases[code]):
        if name == "SetValRange":
            row["range"] = "%s..%s" % (esi, edx)
        elif name == "SetParamCurve":
            row["pc"] = (str(rsi).replace("XGWidget::", ""), "%g" % x0, "%g" % x1)
        elif name == "SetDisplayCurve":
            row["dc"] = (str(rsi).replace("XGWidget::", ""), "%g" % x0, "%g" % x1)
        elif name == "SetDisplayFormat":
            row["fmt"] = str(rsi).replace("Format_", "")
    print("\t".join([str(code), row["range"], *row["pc"], *row["dc"], row["fmt"]]))
