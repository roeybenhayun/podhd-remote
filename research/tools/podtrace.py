#!/usr/bin/env python3
"""Watch what the POD sends to a running bridge:   research/tools/podtrace.py [http://HOST:8765] [--all]

Polls the bridge's /api/trace and prints each message the POD sent, with the time and the gap since
the previous one. The bridge keeps working meanwhile (phone, web UI). Without --all the two chatty
kinds are left out: expression-pedal positions (op 35) and replies carrying a whole preset.
Message format: devices/hd500/README.md. Ctrl-C to stop.
"""
import json
import sys
import time
import urllib.request

argv = [a for a in sys.argv[1:] if not a.startswith("--")]
BASE = (argv[0] if argv else "http://localhost:8765").rstrip("/")
ALL = "--all" in sys.argv


def fetch(after):
    with urllib.request.urlopen("%s/api/trace?after=%d" % (BASE, after), timeout=5) as r:
        return json.loads(r.read().decode())


def main():
    last = fetch(10 ** 9)["last"]                 # start from now
    print("watching %s from message %d" % (BASE, last), flush=True)
    previous = None
    while True:
        try:
            got = fetch(last)
        except Exception as e:
            print("(no answer from the bridge: %s)" % e, flush=True)
            time.sleep(2)
            continue
        if got["last"] < last:                    # the bridge was restarted
            last = 0
            continue
        for n, t, text in got["messages"]:
            last = n
            if not ALL and (text.startswith("<op 35 ") or "+4096 bytes" in text):
                continue
            gap = "" if previous is None else "+%.2fs" % (t - previous)
            previous = t
            print("%s.%03d %8s  #%d  %s" % (time.strftime("%H:%M:%S", time.localtime(t)), int(t * 1000) % 1000, gap, n, text), flush=True)
        time.sleep(0.25)


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        pass
