#!/usr/bin/env python3
"""Load the firmware patch into a Realtek RTL8761B USB Bluetooth dongle (ASUS USB-BT500, TP-Link UB500)
from user space, for kernels whose btrtl driver does not know the chip (before 5.8; the Jetson has 4.9).

  sudo rtl8761b_fw.py [hciN] [--dir DIR] [--check FILE]

Without the patch the dongle runs its ROM firmware: it answers at first and stops answering HCI
commands after a few minutes (journal 18). The patch lives in RAM, so this has to run after every
power-up of the dongle, before bluetoothd uses it.

Same steps as the kernel's drivers/bluetooth/btrtl.c: read the ROM version (vendor command fc6d),
pick the patch for it out of rtl_bt/rtl8761bu_fw.bin, append rtl8761bu_config.bin, send it in
252-byte pieces (vendor command fc20). Done on the HCI user channel, which gives this program the
controller to itself; that needs the adapter to be down and root.

Exit status: 0 patched or already patched, 1 failed, 2 not an unpatched RTL8761B (left alone).
Python 3.6, standard library only.
"""
import ctypes
import os
import re
import socket
import struct
import subprocess
import sys
import time

AF_BLUETOOTH, BTPROTO_HCI, HCI_CHANNEL_USER = 31, 1, 1
HCI_COMMAND_PKT, HCI_EVENT_PKT, EVT_CMD_COMPLETE = 0x01, 0x04, 0x0E
READ_LOCAL_VERSION, RTL_READ_ROM_VERSION, RTL_DOWNLOAD = 0x1001, 0xFC6D, 0xFC20
FRAG = 252
ROM_8761B = (0x000B, 0x8761)            # hci_rev, lmp_subver of the unpatched chip
PROJECT_8761B = 14
EXTENSION_SIG = bytes([0x51, 0x04, 0xFD, 0x77])


def pick_patch(fw, rom_version):
    """-> the patch for this ROM version out of an 'Realtech' epatch file (btrtl.c: rtlbt_parse_firmware)."""
    if fw[:8] != b"Realtech" or fw[-4:] != EXTENSION_SIG:
        raise ValueError("not a Realtek epatch file")
    fw_version, count = struct.unpack_from("<IH", fw, 8)
    p, project = len(fw) - 4, None       # instructions are read backwards from the end
    while p >= 14 + 3:
        opcode, length, data = fw[p - 1], fw[p - 2], fw[p - 3]
        p -= 3
        if opcode == 0xFF:
            break
        if length == 0:
            raise ValueError("epatch instruction with length 0")
        if opcode == 0 and length == 1:
            project = data
            break
        p -= length
    if project != PROJECT_8761B:
        raise ValueError("firmware file is for project %r, not the RTL8761B" % project)
    ids = struct.unpack_from("<%dH" % count, fw, 14)
    lengths = struct.unpack_from("<%dH" % count, fw, 14 + 2 * count)
    offsets = struct.unpack_from("<%dI" % count, fw, 14 + 4 * count)
    for chip_id, length, offset in zip(ids, lengths, offsets):
        if chip_id == rom_version + 1:
            if offset + length > len(fw):
                raise ValueError("patch runs past the end of the file")
            return fw[offset:offset + length - 4] + struct.pack("<I", fw_version), fw_version
    raise ValueError("no patch for ROM version %d (file has %s)" % (rom_version, [i - 1 for i in ids]))


class UserChannel:
    """The controller to ourselves: raw HCI packets, the kernel's Bluetooth stack stays out."""

    def __init__(self, dev):
        self.sock = socket.socket(AF_BLUETOOTH, socket.SOCK_RAW, BTPROTO_HCI)
        addr = struct.pack("<HHH", AF_BLUETOOTH, dev, HCI_CHANNEL_USER)
        libc = ctypes.CDLL("libc.so.6", use_errno=True)
        if libc.bind(self.sock.fileno(), addr, len(addr)) != 0:
            e = ctypes.get_errno()
            raise OSError(e, "cannot take hci%d (%s)" % (dev, os.strerror(e)))
        self.sock.settimeout(3)

    def cmd(self, opcode, params=b""):
        """Send a command, return the parameters of its Command Complete (first byte: status)."""
        self.sock.send(struct.pack("<BHB", HCI_COMMAND_PKT, opcode, len(params)) + params)
        end = time.time() + 3
        while time.time() < end:
            pkt = self.sock.recv(260)
            if len(pkt) >= 6 and pkt[0] == HCI_EVENT_PKT and pkt[1] == EVT_CMD_COMPLETE \
                    and struct.unpack_from("<H", pkt, 4)[0] == opcode:
                return pkt[6:]
        raise socket.timeout("no answer to command %04x" % opcode)

    def close(self):
        self.sock.close()


def running_version(name):
    """-> (hci_rev, lmp_subver) as the kernel knows them while the adapter is up, or None."""
    try:
        out = subprocess.check_output(["hciconfig", name, "version"], stderr=subprocess.STDOUT, timeout=15).decode()
    except (OSError, subprocess.SubprocessError):
        return None
    rev, sub = re.search(r"Revision: 0x([0-9a-f]+)", out), re.search(r"Subversion: 0x([0-9a-f]+)", out)
    return (int(rev.group(1), 16), int(sub.group(1), 16)) if rev and sub and "(93)" in out else None


def local_version(ch):
    for attempt in range(3):                  # the first command after taking the adapter can go unanswered
        try:
            r = ch.cmd(READ_LOCAL_VERSION)
            break
        except socket.timeout:
            if attempt == 2:
                raise
    if r[0] != 0:
        raise OSError("Read Local Version failed, status %d" % r[0])
    hci_ver, hci_rev, lmp_ver, manufacturer, lmp_subver = struct.unpack_from("<BHBHH", r, 1)
    return hci_rev, lmp_subver, manufacturer


def download(ch, blob):
    count = len(blob) // FRAG + 1
    j = 0
    for i in range(count):
        index = j
        j = 1 if index == 0x7F else j + 1
        part = blob[i * FRAG:(i + 1) * FRAG]
        if i == count - 1:
            index |= 0x80
        r = ch.cmd(RTL_DOWNLOAD, bytes([index]) + part)
        if len(r) < 2 or r[0] != 0:
            raise OSError("download refused at piece %d of %d: %s" % (i + 1, count, r.hex()))


def main():
    args = sys.argv[1:]
    here = os.path.dirname(os.path.abspath(__file__))
    fwdir = args[args.index("--dir") + 1] if "--dir" in args else os.path.join(here, "firmware")
    if "--check" in args:                     # parse a firmware file only (no hardware)
        fw = open(args[args.index("--check") + 1], "rb").read()
        for rom in (0, 1, 2, 3):
            try:
                patch, ver = pick_patch(fw, rom)
                print("ROM version %d: patch of %d bytes, firmware version %08x" % (rom, len(patch), ver))
            except ValueError as e:
                print("ROM version %d: %s" % (rom, e))
        return 0
    name = next((a for a in args if a.startswith("hci")), "hci0")
    dev = int(name[3:])
    fw = open(os.path.join(fwdir, "rtl8761bu_fw.bin"), "rb").read()
    cfg_path = os.path.join(fwdir, "rtl8761bu_config.bin")
    cfg = open(cfg_path, "rb").read() if os.path.exists(cfg_path) else b""

    # Right after power-on the kernel and bluetoothd are still bringing the adapter up; taking it away in
    # the middle of that leaves a controller that answers nothing (seen at boot, journal 19). Let it settle.
    for _ in range(20):
        if b"UP RUNNING" in subprocess.check_output(["hciconfig", name]):
            break
        time.sleep(0.5)
    time.sleep(1)
    now = running_version(name)
    if now is not None and now != ROM_8761B:
        print("%s: firmware already loaded (hci_rev %04x, lmp_subver %04x)" % ((name,) + now))
        return 0
    for attempt in range(4):
        try:
            return load(name, dev, fw, cfg)
        except (OSError, ValueError) as e:
            print("%s: attempt %d failed (%s)" % (name, attempt + 1, e), flush=True)
            subprocess.call(["hciconfig", name, "up"])    # the kernel resets and re-reads the controller
            time.sleep(2)
    return 1


def load(name, dev, fw, cfg):
    subprocess.call(["hciconfig", name, "down"])          # the user channel wants the adapter down
    ch = UserChannel(dev)
    try:
        hci_rev, lmp_subver, manufacturer = local_version(ch)
        if manufacturer != 0x005D:
            print("%s: manufacturer %04x is not Realtek, left alone" % (name, manufacturer))
            return 2
        if (hci_rev, lmp_subver) != ROM_8761B:
            print("%s: already patched or another chip (hci_rev %04x, lmp_subver %04x), left alone" % (name, hci_rev, lmp_subver))
            return 0
        r = ch.cmd(RTL_READ_ROM_VERSION)
        if r[0] != 0:
            raise OSError("Read ROM Version failed, status %d" % r[0])
        rom = r[1]
        patch, fw_version = pick_patch(fw, rom)
        blob = patch + cfg
        t = time.time()
        download(ch, blob)
        new_rev, new_subver, _ = local_version(ch)
        print("%s: RTL8761B ROM version %d, sent %d bytes in %.1f s; firmware %08x, now hci_rev %04x lmp_subver %04x"
              % (name, rom, len(blob), time.time() - t, fw_version, new_rev, new_subver))
        return 0 if (new_rev, new_subver) != ROM_8761B else 1
    finally:
        ch.close()


if __name__ == "__main__":
    try:
        sys.exit(main())
    except (OSError, ValueError) as e:
        print("rtl8761b_fw: %s" % e, file=sys.stderr)
        sys.exit(1)
