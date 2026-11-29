#!/usr/bin/env python3
"""Run a scripted experiment: inject GBCI messages via podprobe and photograph
the POD after each step.

usage: research/tools/experiment.py LOG.jsonl OUTDIR STEP [STEP ...]
  STEP is  label            -> just take a photo
       or  label:OP,ARG,... -> send message, wait, take a photo   (args as in podcmd)
options (before LOG): --settle SECONDS (default 0.8)  --exposure N (default 40)
"""
import os
import subprocess
import sys
import time

argv = sys.argv[1:]
settle, exposure = 0.8, "40"
while argv and argv[0].startswith("--"):
    if argv[0] == "--settle":
        settle = float(argv[1])
    elif argv[0] == "--exposure":
        exposure = argv[1]
    argv = argv[2:]
log, outdir, steps = argv[0], argv[1], argv[2:]
here = os.path.dirname(os.path.abspath(__file__))
cam = subprocess.Popen([sys.executable, os.path.join(here, "snap_seq.py"), outdir, "--exposure", exposure],
                       stdin=subprocess.PIPE, stdout=subprocess.PIPE, universal_newlines=True)
assert cam.stdout.readline().strip() == "ready"
for step in steps:
    label, _, msg = step.partition(":")
    if msg:
        out = subprocess.check_output([sys.executable, os.path.join(here, "podcmd.py"), log, "send"]
                                      + msg.split(",") + ["--wait", "0.3"], universal_newlines=True)
        print("[%s]\n%s" % (label, out.rstrip()))
        time.sleep(settle)
    cam.stdin.write(label + "\n")
    cam.stdin.flush()
    print("photo:", cam.stdout.readline().strip())
cam.stdin.close()
cam.wait()
