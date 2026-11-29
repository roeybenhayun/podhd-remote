#!/usr/bin/env python3
"""Drive the POD HD500 Edit window: screenshots and mouse clicks.

Needs research/tools/podprobe.py attached (screenshots are rendered by the editor itself
via research/tools/ui_shot.expr, so no Screen Recording permission is needed) and
Accessibility permission for the terminal (clicks are synthetic mouse events).

usage:
  research/tools/ui.py LOG shot OUT.png [--window N]
  research/tools/ui.py LOG click X Y [--double] [--then-shot OUT.png]   X,Y in screenshot pixels
  research/tools/ui.py LOG drag X0 Y0 X1 Y1 [--then-shot OUT.png]
  research/tools/ui.py LOG windows
"""
import json
import os
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
BUNDLE = "com.line6.podx4edit"
SCALE = 2          # screenshot pixels per screen point (Retina)

JXA = r'''
ObjC.import('CoreGraphics');
function run(argv) {
  var pts = JSON.parse(argv[0]), clicks = parseInt(argv[1]);
  function ev(type, p, n) {
    var e = $.CGEventCreateMouseEvent(null, type, $.CGPointMake(p[0], p[1]), 0);
    $.CGEventSetIntegerValueField(e, 1, n);          // kCGMouseEventClickState
    $.CGEventPost(0, e); delay(0.03);
  }
  ev(5, pts[0], 1);                                   // move
  if (pts.length == 1) {
    for (var n = 1; n <= clicks; n++) { ev(1, pts[0], n); ev(2, pts[0], n); }
  } else {
    ev(1, pts[0], 1);
    var steps = 12;
    for (var i = 1; i <= steps; i++)
      ev(6, [pts[0][0] + (pts[1][0]-pts[0][0])*i/steps, pts[0][1] + (pts[1][1]-pts[0][1])*i/steps], 1);
    ev(2, pts[1], 1);
  }
}'''


def osa(script, *args, lang="AppleScript"):
    return subprocess.run(["osascript", "-l", lang, "-e", script] + list(args),
                          stdout=subprocess.PIPE, stderr=subprocess.STDOUT, universal_newlines=True).stdout.strip()


def windows():
    out = osa('tell application "System Events" to tell (first application process whose bundle identifier is "%s")\n'
              'set o to ""\nrepeat with w in windows\nset p to position of w\nset s to size of w\n'
              'set o to o & (item 1 of p) & "," & (item 2 of p) & "," & (item 1 of s) & "," & (item 2 of s) & "," & (name of w) & linefeed\n'
              'end repeat\nreturn o\nend tell' % BUNDLE)
    res = []
    for line in out.splitlines():
        parts = line.split(",", 4)
        if len(parts) == 5:
            res.append({"x": int(parts[0]), "y": int(parts[1]), "w": int(parts[2]), "h": int(parts[3]), "name": parts[4]})
    return res


def shot(log, out, index=0):
    expr = open(os.path.join(HERE, "ui_shot.expr")).read().replace("OUTPATH", os.path.abspath(out)).replace("WINDEX", str(index))
    r = subprocess.run([sys.executable, os.path.join(HERE, "podcmd.py"), log, "expr", " ".join(expr.split("\n")), "--wait", "20"],
                       stdout=subprocess.PIPE, stderr=subprocess.STDOUT, universal_newlines=True).stdout
    ret = int(r.split("'ret': ")[1].split("}")[0].split(",")[0]) if "'ret': " in r else None
    if ret is None:
        raise SystemExit("screenshot failed: " + r)
    return (ret // 1000) % 1000, ret // 1000000          # content width, height in points


def to_screen(win, content_h, x, y):
    title = win["h"] - content_h                          # title bar height
    return [win["x"] + x / SCALE, win["y"] + title + y / SCALE]


def main():
    a = sys.argv[1:]
    log, cmd = a[0], a[1]
    then = a[a.index("--then-shot") + 1] if "--then-shot" in a else None
    if cmd == "windows":
        print(json.dumps(windows(), indent=1))
    elif cmd == "shot":
        idx = int(a[a.index("--window") + 1]) if "--window" in a else 0
        print("content %dx%d points" % shot(log, a[2], idx))
    elif cmd in ("click", "drag"):
        win = windows()[0]
        content_h = win["h"] - 28
        n = 2 if cmd == "click" else 4
        xy = [float(v) for v in a[2:2 + n]]
        pts = [to_screen(win, content_h, xy[i], xy[i + 1]) for i in range(0, n, 2)]
        osa('tell application id "%s" to activate' % BUNDLE)
        time.sleep(0.4)
        print(osa(JXA, json.dumps(pts), "2" if "--double" in a else "1", lang="JavaScript") or "ok", pts)
        if then:
            time.sleep(0.8)
            print("content %dx%d points" % shot(log, then))


if __name__ == "__main__":
    main()
