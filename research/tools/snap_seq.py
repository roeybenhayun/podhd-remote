#!/usr/bin/env python3
"""Keep the webcam open and save a frame each time a line arrives on stdin.

Each stdin line is a label; the frame is written to OUTDIR/<label>.jpg.
Keeping the device open avoids the ~1.5 s exposure settle per shot.
usage: research/tools/snap_seq.py OUTDIR [--exposure N] [--crop x0,y0,x1,y1] [--frames N]
"""
import argparse
import os
import subprocess
import sys
import time

import cv2

ap = argparse.ArgumentParser()
ap.add_argument("outdir")
ap.add_argument("--exposure", type=int, default=40)
ap.add_argument("--crop")
ap.add_argument("--frames", type=int, default=12)
a = ap.parse_args()
os.makedirs(a.outdir, exist_ok=True)
cap = cv2.VideoCapture(0, cv2.CAP_AVFOUNDATION)
cap.set(3, 1920)
cap.set(4, 1080)
here = os.path.dirname(os.path.abspath(__file__))
subprocess.check_call([sys.executable, os.path.join(here, "cam_exposure.py"), "--exposure", str(a.exposure)])
t0 = time.time()
while time.time() - t0 < 1.5:
    cap.read()
print("ready", flush=True)
for line in sys.stdin:
    label = line.strip()
    if not label:
        continue
    for _ in range(6):  # flush buffered frames
        cap.read()
    # The footswitch LEDs are multiplexed: at the short exposure the LCD needs,
    # a single frame can catch an LED in its off phase. Keep the per-pixel max
    # over several frames.
    f = None
    for _ in range(a.frames):
        ok, g = cap.read()
        if ok:
            f = g if f is None else cv2.max(f, g)
    if a.crop:
        x0, y0, x1, y1 = map(int, a.crop.split(","))
        f = f[y0:y1, x0:x1]
    p = os.path.join(a.outdir, label + ".jpg")
    cv2.imwrite(p, f)
    print(p, flush=True)
cap.release()
