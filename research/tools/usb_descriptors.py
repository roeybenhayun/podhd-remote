#!/usr/bin/env python3
"""Print the POD HD500's USB descriptors (read-only; claims nothing)."""
import libusb_package
import usb.core
import usb.util

VID, PID = 0x0E41, 0x414D

dev = libusb_package.find(idVendor=VID, idProduct=PID)
if dev is None:
    raise SystemExit("POD HD500 not found")
print(dev)
