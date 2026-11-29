#!/usr/bin/env python3
"""POD HD500 control app: local web server + USB bridge.

  .venv/bin/python bridge/server.py            talk to the POD over USB (Line 6 driver must be detached); waits for the POD
                                            when it is off and stays up when it is switched off
  .venv/bin/python bridge/server.py --demo     no hardware: simulated POD backed by devices/hd500/presets/
  options: --port 8765   --lan (listen on all interfaces so a phone on the same Wi-Fi can connect)
           --ble (also offer the Bluetooth LE link for the phone app, see docs/link-protocol.md)
           --no-store (refuse to write stored presets: no Save to the POD, no Restore)

API (JSON):
  GET  /api/state            full state (current preset decoded, preset names, ...)
  GET  /api/events           server-sent events: the same state object whenever anything changes
  GET  /api/trace?after=N    raw messages received from the POD since trace number N (research/tools/podtrace.py)
  GET  /api/snapshot         fresh read of the edit buffer (hex) and of the device globals; reads only, a few seconds
  POST /api/cmd              one command, e.g. {"op":"param","slot":7,"id":1058013185,"value":0.5}
                             (the commands: docs/link-protocol.md)
  GET  /                     the UI (ui)
"""
import json
import mimetypes
import os
import queue
import sys
from http.server import BaseHTTPRequestHandler, HTTPServer

try:
    from http.server import ThreadingHTTPServer
except ImportError:                     # Python 3.6 (JetPack 4 on the Jetson bridge)
    import socketserver

    class ThreadingHTTPServer(socketserver.ThreadingMixIn, HTTPServer):
        daemon_threads = True

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from bridge.hub import Hub, SimPod, PodHD          # noqa: E402

STATIC = os.path.join(ROOT, "ui")
mimetypes.add_type("image/webp", ".webp")        # not in the table before Python 3.11
hub = None


class Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, *args):
        pass

    def _json(self, obj, status=200):
        body = json.dumps(obj).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        path = self.path.split("?")[0]
        if path == "/api/state":
            return self._json(hub.state())
        if path == "/api/events":
            return self._events()
        if path == "/api/snapshot":
            return self._json(hub.snapshot())
        if path == "/api/trace":
            query = self.path.partition("?")[2]
            after = next((int(v) for k, _, v in (p.partition("=") for p in query.split("&")) if k == "after" and v.isdigit()), 0)
            return self._json(hub.trace_after(after))
        rel = "index.html" if path == "/" else path.lstrip("/")
        full = os.path.normpath(os.path.join(STATIC, rel))
        if not full.startswith(STATIC) or not os.path.isfile(full):
            return self._json({"error": "not found"}, 404)
        body = open(full, "rb").read()
        self.send_response(200)
        self.send_header("Content-Type", mimetypes.guess_type(full)[0] or "application/octet-stream")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-cache")
        self.end_headers()
        self.wfile.write(body)

    def _events(self):
        self.send_response(200)
        self.send_header("Content-Type", "text/event-stream")
        self.send_header("Cache-Control", "no-store")
        self.send_header("Connection", "close")
        self.end_headers()
        q = hub.subscribe()
        try:
            self.wfile.write(b"data: " + json.dumps(hub.state()).encode() + b"\n\n")
            self.wfile.flush()
            while True:
                try:
                    payload = q.get(timeout=15)
                    self.wfile.write(b"data: " + payload.encode() + b"\n\n")
                except queue.Empty:
                    self.wfile.write(b": keep-alive\n\n")
                self.wfile.flush()
        except (BrokenPipeError, ConnectionResetError, OSError):
            pass
        finally:
            hub.unsubscribe(q)
            self.close_connection = True

    def do_POST(self):
        if self.path != "/api/cmd":
            return self._json({"error": "not found"}, 404)
        try:
            cmd = json.loads(self.rfile.read(int(self.headers.get("Content-Length", 0))) or b"{}")
            self._json(hub.command(cmd))
        except Exception as e:
            self._json({"ok": False, "error": str(e)}, 400)


def main():
    global hub
    argv = sys.argv[1:]
    port = int(argv[argv.index("--port") + 1]) if "--port" in argv else 8765
    host = "0.0.0.0" if "--lan" in argv else "127.0.0.1"
    if "--demo" in argv:
        mode, hub = "demo", Hub(SimPod(), "demo", allow_store="--no-store" not in argv)
    else:
        # The POD does not have to be there: the Hub waits for it, and waits again when it is switched off.
        # (On a Mac the Line 6 driver holds the device while it is loaded; see docs/journal/06-raw-usb.md.)
        mode, hub = "usb", Hub(None, "usb", allow_store="--no-store" not in argv, open_dev=PodHD)
    if "--ble" in argv:
        from bridge.ble.link import BleBridge
        BleBridge(hub).start()
    srv = ThreadingHTTPServer((host, port), Handler)
    srv.daemon_threads = True
    print("POD HD500 app (%s) on http://%s:%d/" % (mode, "localhost" if host == "127.0.0.1" else host, port), flush=True)
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
