#!/usr/bin/env python3
"""Client for research/tools/podprobe.py: queue a command, wait for its reply, and show
the GBCI traffic that followed.

usage:
  research/tools/podcmd.py LOG.jsonl info
  research/tools/podcmd.py LOG.jsonl send OP [ARG ...]        ints; 0x.. ok; f:0.5 = float bits
  research/tools/podcmd.py LOG.jsonl read ADDR N
  research/tools/podcmd.py LOG.jsonl expr 'C expression'
options: --wait SECONDS  how long to collect traffic after the reply (default 1.0)
"""
import json
import os
import struct
import sys
import time


def num(s):
    if s.startswith("f:"):
        return struct.unpack("<I", struct.pack("<f", float(s[2:])))[0]
    return int(s, 0) & 0xFFFFFFFF


def main():
    argv = sys.argv[1:]
    wait = 1.0
    if "--wait" in argv:
        i = argv.index("--wait")
        wait = float(argv[i + 1])
        del argv[i:i + 2]
    log, kind, rest = argv[0], argv[1], argv[2:]
    cid = int(time.time() * 1000) % 1000000000
    c = {"id": cid, "cmd": kind}
    if kind == "send":
        c.update(op=num(rest[0]), args=[num(a) for a in rest[1:]])
    elif kind == "read":
        c.update(addr=int(rest[0], 0), n=int(rest[1], 0))
    elif kind == "expr":
        c.update(e=rest[0])
    start = os.path.getsize(log) if os.path.exists(log) else 0
    with open(log + ".cmd", "a") as f:
        f.write(json.dumps(c) + "\n")
    deadline, replied_at = time.time() + 30, None
    seen = 0
    while time.time() < deadline:
        with open(log) as f:
            f.seek(start)
            lines = f.read().splitlines()
        for line in lines[seen:]:
            r = json.loads(line)
            show(r)
            if r.get("dir") == "reply" and r.get("id") == cid:
                replied_at = time.time()
        seen = len(lines)
        if replied_at and time.time() - replied_at > wait:
            return
        time.sleep(0.05)
    print("timed out waiting for reply")


def show(r):
    d = r.get("dir")
    if d in ("send", "inject", "recv"):
        args = " ".join("%08x" % a for a in r.get("args", []))
        extra = " +%d bytes" % (len(r["data"]) // 2) if "data" in r else ""
        arrow = {"send": "app >", "inject": "inj >", "recv": "    <"}[d]
        print("%s op %02x  %s%s" % (arrow, r.get("op", -1), args, extra))
    elif d == "reply":
        print("reply:", {k: v for k, v in r.items() if k not in ("dir", "t", "id")})
    else:
        print(d, {k: (v if not isinstance(v, list) else [x[:64] for x in v]) for k, v in r.items() if k not in ("dir", "t")})


if __name__ == "__main__":
    main()
