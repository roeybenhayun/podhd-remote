#!/usr/bin/env python3
"""Grab one frame from the webcam pointed at the POD's LCD.

usage: research/tools/lcd_snap.py OUT.jpg [--cam N] [--list]
"""
import argparse
import sys
import time

import cv2

ap = argparse.ArgumentParser()
ap.add_argument("out", nargs="?", default="lcd.jpg")
ap.add_argument("--cam", type=int, default=0)
ap.add_argument("--list", action="store_true", help="probe camera indices 0-3")
ap.add_argument("--warmup", type=float, default=1.5, help="seconds to let exposure settle")
a = ap.parse_args()

if a.list:
    for i in range(4):
        c = cv2.VideoCapture(i, cv2.CAP_AVFOUNDATION)
        ok = c.isOpened() and c.read()[0]
        print(i, "ok" if ok else "-", int(c.get(3)), "x", int(c.get(4)))
        c.release()
    sys.exit(0)

cap = cv2.VideoCapture(a.cam, cv2.CAP_AVFOUNDATION)
cap.set(cv2.CAP_PROP_FRAME_WIDTH, 1920)
cap.set(cv2.CAP_PROP_FRAME_HEIGHT, 1080)
if not cap.isOpened():
    raise SystemExit("cannot open camera %d (camera permission?)" % a.cam)
t0 = time.time()
frame = None
while time.time() - t0 < a.warmup:
    ok, f = cap.read()
    if ok:
        frame = f
cap.release()
if frame is None:
    raise SystemExit("no frame")
cv2.imwrite(a.out, frame)
print(a.out, frame.shape[1], "x", frame.shape[0])
