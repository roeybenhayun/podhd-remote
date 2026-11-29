"""Versions of the major components. Shown in the UI under Setup.

  app       the phone app and the UI it carries          0.2.N, counted by tools/version.sh
  bridge    this side: server, Hub, USB and Bluetooth    0.2.N, counted by tools/version.sh
  protocol  what the two say to each other               PROTOCOL below, raised by hand

PROTOCOL is MAJOR.MINOR for the commands and state (docs/link-protocol.md, the same over HTTP)
and for how they travel over Bluetooth. Raise it - here and in ui/transport.js - and say what
changed:
  MAJOR  when an app and a bridge with different numbers may not work together (the app warns about it)
  MINOR  when something was added that an older app or bridge simply does not use

  1.0  first link: framing, hello/sync, commands, names/state/reply (journal 12)
  2.0  the shell's "link" message (MTU), INFO characteristic and pairing, encrypted writes (journals 18, 21)
  2.1  store takes a destination and a name and answers when the unit holds it; restore, tone_save / tone_load /
       tone_delete; state carries backups, tones, message_n (journal 26)
  2.2  state carries pod / ready: the bridge stays up while the POD is off (journal 27)
"""
import json
import os
import subprocess

PROTOCOL = "2.2"
ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")


def _counted(component):
    try:
        return subprocess.check_output([os.path.join(ROOT, "tools", "version.sh"), component], stderr=subprocess.DEVNULL).decode().strip() or "unknown"
    except Exception:
        return "unknown"


def _load():
    """On the bridge box deploy.sh leaves the numbers in the file VERSION; in the repository they are counted."""
    try:
        with open(os.path.join(ROOT, "VERSION")) as f:
            v = json.load(f)
        return str(v["bridge"]), str(v["ui"])
    except (OSError, ValueError, KeyError, TypeError):
        return _counted("bridge"), _counted("app")


BRIDGE, UI = _load()          # UI: the version of the web UI this bridge serves (= the app version it was deployed from)
