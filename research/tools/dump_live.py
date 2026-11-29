#!/usr/bin/env python3
"""Dump a named data object from the *running* editor's memory via podprobe.

Some tables (e.g. FXModels) are filled in by C++ static initialisers, so the
on-disk bytes are zero. usage: research/tools/dump_live.py LOG.jsonl SYMBOL OUT.bin [SIZE]
"""
import json
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from macho import MachO  # noqa: E402


def rpc(log, cmd):
    cid = int(time.time() * 1e6) % 10**12
    cmd["id"] = cid
    start = os.path.getsize(log)
    with open(log + ".cmd", "a") as f:
        f.write(json.dumps(cmd) + "\n")
    t0 = time.time()
    while time.time() - t0 < 30:
        with open(log) as f:
            f.seek(start)
            for line in f:
                if not line.endswith("\n"):
                    break
                r = json.loads(line)
                if r.get("dir") == "reply" and r.get("id") == cid:
                    if not r.get("ok"):
                        raise RuntimeError(r.get("error"))
                    return r
        time.sleep(0.02)
    raise RuntimeError("timeout")


if __name__ == "__main__":
    log, sym, out = sys.argv[1:4]
    m = MachO()
    addr = m.sym(sym)
    size = int(sys.argv[4], 0) if len(sys.argv) > 4 else m.size_of(sym)
    slide = rpc(log, {"cmd": "info"})["slide"]
    buf = b""
    while len(buf) < size:
        n = min(0x1800, size - len(buf))
        buf += bytes.fromhex(rpc(log, {"cmd": "read", "addr": addr + slide + len(buf), "n": n})["data"])
    open(out, "wb").write(buf)
    print("%s: %d bytes from %#x (slide %#x) -> %s" % (sym, len(buf), addr, slide, out))
