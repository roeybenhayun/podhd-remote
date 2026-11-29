#!/usr/bin/env python3
"""Decode the opcode jump table in L6GBCIComm::GBCICallback and name each
inbound opcode after the L6X4E_Controller::Notify* handler it reaches.

Static only: reads the editor binary + research/notes/static/L6GBCIComm.asm.
"""
import os
import re
import struct
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from macho import MachO  # noqa: E402

m = MachO()
JT = 0x10001BCB0          # leaq 0x6ed(%rip) at 0x10001b5bc
NOPS = 0x37               # cmpb $0x36, %sil ; ja default

asm_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "notes", "static", "L6GBCIComm.asm")
lines = [l.rstrip("\n") for l in open(asm_path)]
start = next(i for i, l in enumerate(lines) if l.startswith("L6GBCIComm::GBCICallback"))
insns = []
for l in lines[start + 1:]:
    mm = re.match(r"([0-9a-f]{16})\t(.*)", l)
    if mm:
        insns.append((int(mm.group(1), 16), mm.group(2)))
addr_index = {a: i for i, (a, _) in enumerate(insns)}

# INotify vtable = L6X4E_Controller's primary vtable; map slot offset -> method name.
by_addr = {}
for name, a in m.syms.items():
    by_addr.setdefault(a, name)
vt = m.sym("vtable for L6X4E_Controller") + 0x10
slots = {}
for off in range(0, 0x100, 8):
    fn = struct.unpack("<Q", m.read(vt + off, 8))[0]
    slots[off] = by_addr.get(fn, "%#x" % fn)

targets = [JT + struct.unpack("<i", m.read(JT + 4 * op, 4))[0] for op in range(NOPS)]
default = max(set(targets), key=targets.count)
for op, t in enumerate(targets):
    if t == default:
        continue
    i = addr_index.get(t)
    desc, nwords = "?", []
    for a, text in insns[i:i + 40]:
        c = re.search(r"cmpw\t\$(0x[0-9a-f]+), %r12w", text)
        if c:
            nwords.append(int(c.group(1), 16))
        mm = re.search(r"callq\t\*(0x[0-9a-f]+)\(%r", text)
        if mm:
            desc = slots.get(int(mm.group(1), 16), mm.group(1))
            break
        if "L6SyncEvent::Fire" in text:
            desc = "(completes a pending request: SyncEvent::Fire)"
            break
        if "jmp" in text and "jmpq" not in text and not text.startswith("j") is False:
            pass
    print("op 0x%02x  nargs %-10s -> %s" % (op, ",".join(map(str, nwords)) or "-", desc.split("(")[0] if desc.startswith("L6") else desc))
