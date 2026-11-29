#!/usr/bin/env python3
"""Write ui/sample.json: the state the UI shows when it has never been connected to a bridge.

  .venv/bin/python tools/mksample.py        (simulated POD from devices/hd500/presets/, set list 1 preset 04B)
"""
import json
import os
import sys
import time

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
sys.path.insert(0, ROOT)
from bridge.hub import Hub, SimPod          # noqa: E402

hub = Hub(SimPod(), "demo")
for _ in range(100):                       # the hub reads the simulated unit on its own thread
    s = hub.state()
    if s["patch"].get("name") and not hub.jobs.qsize():
        break
    time.sleep(0.05)
time.sleep(0.2)
s = hub.state()
s.update(snapshot="sample", version=0, task=None, message="", error="", pedals={})
out = os.path.join(ROOT, "ui", "sample.json")
json.dump(s, open(out, "w"), separators=(",", ":"))
print("%s: %s / %s, %d bytes" % (os.path.relpath(out, ROOT), s["setlists"][s["setlist"]], s["patch"]["name"], os.path.getsize(out)))
