#!/usr/bin/env python3
"""Set manual exposure on the Logitech C925e via raw UVC control requests.

The POD's backlit LCD saturates under auto-exposure. macOS has no API for UVC
exposure on external cameras, so we send the class requests on endpoint 0
(no interface claim needed; works while the camera is streaming).

usage: research/tools/cam_exposure.py [--auto | --exposure N] [--gain N] [--show]
  exposure is in units of 100 us (UVC CT_EXPOSURE_TIME_ABSOLUTE)
"""
import argparse
import struct

import libusb_package
import usb.core

VID, PID = 0x046D, 0x085B
SET_CUR, GET_CUR, GET_MIN, GET_MAX = 0x01, 0x81, 0x82, 0x83
CT_AE_MODE, CT_EXPOSURE_ABS = 0x02, 0x04
PU_GAIN = 0x04

ap = argparse.ArgumentParser()
ap.add_argument("--auto", action="store_true")
ap.add_argument("--exposure", type=int)
ap.add_argument("--gain", type=int)
ap.add_argument("--show", action="store_true")
a = ap.parse_args()

dev = libusb_package.find(idVendor=VID, idProduct=PID)
if dev is None:
    raise SystemExit("webcam not found")

# Locate the VideoControl interface and its camera-terminal / processing-unit IDs.
vc_if = cam_id = pu_id = None
for intf in dev.get_active_configuration():
    if intf.bInterfaceClass == 0x0E and intf.bInterfaceSubClass == 0x01:
        vc_if = intf.bInterfaceNumber
        x = bytes(intf.extra_descriptors)
        i = 0
        while i < len(x) and x[i]:
            ln, dtype, sub = x[i], x[i + 1], x[i + 2]
            if dtype == 0x24 and sub == 0x02 and struct.unpack_from("<H", x, i + 4)[0] == 0x0201:
                cam_id = x[i + 3]
            if dtype == 0x24 and sub == 0x05:
                pu_id = x[i + 3]
            i += ln
        break
if vc_if is None or cam_id is None:
    raise SystemExit("no UVC camera terminal found")


# pyusb's Device.ctrl_transfer() claims the interface for interface-recipient
# requests, which macOS refuses while the UVC driver owns it. Endpoint-0
# transfers do not need a claim, so go straight to the backend.
import array  # noqa: E402

dev._ctx.managed_open()
_be, _h = dev._ctx.backend, dev._ctx.handle


def get(req, unit, sel, n):
    buf = array.array("B", bytes(n))
    got = _be.ctrl_transfer(_h, 0xA1, req, sel << 8, (unit << 8) | vc_if, buf, 1000)
    return bytes(buf[:got])


def put(unit, sel, data):
    _be.ctrl_transfer(_h, 0x21, SET_CUR, sel << 8, (unit << 8) | vc_if, array.array("B", data), 1000)


if a.auto:
    put(cam_id, CT_AE_MODE, bytes([8]))  # aperture priority = normal auto
if a.exposure is not None:
    put(cam_id, CT_AE_MODE, bytes([1]))  # manual
    put(cam_id, CT_EXPOSURE_ABS, struct.pack("<I", a.exposure))
if a.gain is not None and pu_id is not None:
    put(pu_id, PU_GAIN, struct.pack("<H", a.gain))

if a.show or not (a.auto or a.exposure is not None or a.gain is not None):
    print("VC interface %d, camera terminal %d, processing unit %s" % (vc_if, cam_id, pu_id))
    print("AE mode  :", get(GET_CUR, cam_id, CT_AE_MODE, 1)[0])
    for name, req in (("cur", GET_CUR), ("min", GET_MIN), ("max", GET_MAX)):
        print("exposure %s:" % name, struct.unpack("<I", get(req, cam_id, CT_EXPOSURE_ABS, 4))[0])
    if pu_id is not None:
        for name, req in (("cur", GET_CUR), ("min", GET_MIN), ("max", GET_MAX)):
            print("gain %s    :" % name, struct.unpack("<H", get(req, pu_id, PU_GAIN, 2))[0])
