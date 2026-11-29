#!/usr/bin/env python3
"""Run a list of UI actions against the editor and print what each one made it send.

usage: research/tools/uirun.py LOG "label: click X Y" "label: drag X0 Y0 X1 Y1" ... [--shot OUT.png]
Each action goes through research/tools/ui.py; messages come from the probe log.
"""
import os
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
log, steps = sys.argv[1], sys.argv[2:]
shot = None
if "--shot" in steps:
    i = steps.index("--shot")
    shot = steps[i + 1]
    del steps[i:i + 2]
for step in steps:
    label, cmd = step.split(":", 1)
    n0 = sum(1 for _ in open(log))
    subprocess.run([sys.executable, os.path.join(HERE, "ui.py"), log] + cmd.split(), stdout=subprocess.DEVNULL)
    time.sleep(0.8)
    out = subprocess.run([sys.executable, os.path.join(HERE, "uilog.py"), log, str(n0)],
                         stdout=subprocess.PIPE, universal_newlines=True).stdout
    print("== %s\n%s" % (label.strip(), out.rstrip() or "   (nothing sent)"), flush=True)
if shot:
    subprocess.run([sys.executable, os.path.join(HERE, "ui.py"), log, "shot", shot], stdout=subprocess.DEVNULL)
