"""The hub of the bridge: the layer between the UI and the POD HD500.

SimPod  - offline stand-in for the pedalboard, backed by the preset library in
          devices/hd500/presets/. Speaks the same messages as the real unit (subset), so the
          whole app can run and be tested without hardware.
Hub     - owns one device (real PodHD over USB, or SimPod), keeps a local mirror
          of the edit buffer, applies UI commands and device notifications to
          it, and publishes decoded state to subscribers.
"""
import collections
import json
import os
import hashlib
import queue
import shutil
import stat
import struct
import sys
import threading
import time

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
sys.path.insert(0, ROOT)
from bridge import versions                                       # noqa: E402
from devices.hd500 import patch                                   # noqa: E402
from devices.hd500.protocol import PodHD, Message, f2w, w2f      # noqa: E402

EDIT = 0xFFFFFFFF
LIBRARY = os.path.join(ROOT, "devices", "hd500", "presets")
# What the bridge keeps on its own disk (not in git, left alone by deploy.sh):
#   backups/original/     the safety backup: all 512 presets as they were before this program ever wrote a stored
#                         preset. Made once, read-only, and nothing here changes or removes it.
#   backups/<date_time>/  backups made from the UI (Setup)
#   backups/replaced/     every stored preset as it was just before a save or a restore overwrote it
#   tones/                "My tones": copies of the edit buffer saved from the UI, not tied to a POD slot
BACKUPS = os.path.join(ROOT, "backups")
TONES = os.path.join(ROOT, "tones")
ORIGINAL, REPLACED = "original", "replaced"
REPLACED_KEEP = 2000
PRESET_FILE = "setlist%d-preset%02d.bin"


def slot_label(p):
    return "%02d%s" % (p // 4 + 1, "ABCD"[p % 4])


def tone_name(data):
    return bytes(data[:16]).decode("latin1").rstrip()


def load_library():
    """-> (setlist_names[8], names[8][64], files[8][64]) from devices/hd500/presets/index.json."""
    idx = json.load(open(os.path.join(LIBRARY, "index.json")))
    names = [[""] * 64 for _ in range(8)]
    files = [[None] * 64 for _ in range(8)]
    for e in idx["presets"]:
        names[e["setlist"]][e["preset"]] = e["name"]
        files[e["setlist"]][e["preset"]] = os.path.join(LIBRARY, e["file"])
    return idx["setlists"], names, files


class SimPod(PodHD):
    """Simulated POD HD500. Stored presets come from devices/hd500/presets/ and are never written back to disk."""

    def __init__(self):
        self.setlists, _, files = load_library()
        self.store = [[open(f, "rb").read() for f in row] for row in files]
        self.globals = {8: 13, 9: 0, 0x0E: 0, 0x0F: 7, 0x10: 0, 0x11: 7}
        self.buf = bytearray(self.store[0][13])
        self._out = collections.deque()
        self.errors = 0

    def close(self):
        pass

    def _emit(self, op, args=(), data=b""):
        self._out.append(Message(op, args, data, src=0x40, dst=0x05, seq=1))

    def recv(self, timeout=1.0):
        if self._out:
            return self._out.popleft()
        time.sleep(min(timeout, 0.02))
        return None

    def drain(self, quiet=0.15):
        out = list(self._out)
        self._out.clear()
        return out

    def send(self, op, args=(), data=b""):
        a = list(args)
        if op == 0x00:                                        # GetTone
            idx = a[0]
            self._emit(0x01, [], bytes(self.buf) if idx == EDIT else self.store[idx >> 16][idx & 0xFFFF])
        elif op == 0x02:                                      # WriteTone
            if a[0] == EDIT:
                self.buf = bytearray(data)
            else:
                self.store[a[0] >> 16][a[0] & 0xFFFF] = bytes(data)
            self._emit(0x03, [0])
        elif op == 0x11:
            patch.set_model(self.buf, a[1], a[2])
            self._emit(0x13, [0, a[1], 1])
        elif op == 0x13:
            patch.set_enabled(self.buf, a[1], a[2])
        elif op == 0x14:
            patch.set_tempo_sync(self.buf, a[1], a[2])
        elif op in (0x2D, 0x2E, 0x2F):
            patch.set_param(self.buf, a[1], a[3], w2f(a[4]) if a[2] == 1 else a[4], a[2] == 1, op - 0x2D)
        elif op == 0x30:
            patch.set_controller(self.buf, a[1], a[3], a[4])
        elif op == 0x16:
            patch.set_sys(self.buf, a[2], w2f(a[3]) if a[1] == 1 else a[3])
        elif op == 0x21:
            self._emit(0x22, [0, a[0], self.globals.get(a[0], 0)])
        elif op == 0x28:
            name = self.setlists[a[0]].encode("latin1")[:16].ljust(16, b" ")
            self._emit(0x29, [a[0]] + list(struct.unpack("<4I", name)))
        elif op == 0x20:
            self.globals[a[1]] = a[2]
            self._emit(0x23)
            if a[1] in (8, 9):
                self.buf = bytearray(self.store[self.globals[9]][self.globals[8]])
                self._emit(0x2C, [self.globals[9]])
                self._emit(0x27, [self.globals[8]])
                self._emit(0x01, [], bytes(self.buf))


class Hub:
    def __init__(self, dev, mode, allow_store=True, open_dev=None):
        """dev: the device, or None with open_dev = a function that opens it (raises while it is not there). With
        open_dev the Hub waits for the unit, and waits again whenever it goes away (switched off, unplugged)."""
        self.dev, self.mode, self.allow_store = None, mode, allow_store
        self._open, self._lost, self._why = open_dev, False, None
        self.pod = "off"                      # "off": not on USB / "starting": on USB, not answering yet / "on"
        self.lock = threading.RLock()
        self.jobs = queue.Queue()
        self.subs = []
        self.setlists, self.names, self._library = load_library()
        self.disk = mode != "demo"            # the simulator keeps "My tones" in memory; its safety backup is the preset library
        self.backups, self.tones, self._tone_list = [], {}, []
        self.message_n = 0
        self.ready = False                    # pod == "on": the unit has answered and its state has been read
        self._scan_backups()
        self._scan_tones()
        self.setlist, self.preset = 0, 0
        self.buf = bytearray(0x1000)
        self.dirty = False
        self.pedals = {}
        self.task = None                      # {"name", "done", "total"} while a long job runs
        self.message = ""
        self.last_error = ""
        self._publish_needed = True
        self._resync_at = None
        self._version = 0
        self._running = True
        # Trace of everything the device sends (replies and its own events), for looking at the protocol on a
        # running bridge: GET /api/trace, research/tools/podtrace.py. Kept in memory only.
        self.trace, self._trace_n = collections.deque(maxlen=4000), 0
        if dev is not None:
            self._attach(dev)
        self.thread = threading.Thread(target=self._loop, daemon=True)
        self.thread.start()

    def _attach(self, dev):
        recv = dev.recv

        def traced(timeout=1.0):
            m = recv(timeout)
            if m is not None:
                self._trace_n += 1
                self.trace.append((self._trace_n, time.time(), repr(m)))
            return m
        dev.recv = traced
        dev.on_lost = lambda: setattr(self, "_lost", True)       # called from the device's reader thread
        self.dev, self._lost = dev, False
        self._set_pod("starting")

    def _set_pod(self, state):
        with self.lock:
            self.pod, self.ready, self.last_error = state, state == "on", ""
            self._publish_needed = True

    # ---- worker thread: the only code that touches the device --------------
    def _loop(self):
        last_pub = 0.0
        while self._running:
            try:
                if self._lost and self.dev is not None:
                    self._drop()
                if self.dev is None:
                    self._find()
                elif self.pod != "on":
                    self._startup()
                else:
                    self._serve()
            except Exception as e:                       # keep serving; show the error in the UI
                self.last_error = "%s: %s" % (type(e).__name__, e)
                self._publish_needed = True
            if self._publish_needed and time.time() - last_pub > 0.05:
                self._publish_needed = False
                last_pub = time.time()
                self._publish()

    def _serve(self):
        try:
            job = self.jobs.get(timeout=0.03)
        except queue.Empty:
            job = None
        if job:
            job()
        while True:
            m = self.dev.recv(0.01)
            if m is None:
                break
            self._handle(m)
        if self._resync_at and time.time() >= self._resync_at and self.jobs.empty():
            self._resync_at = None
            self._read_edit_buffer()

    def _find(self):
        """No unit: look for it once a second."""
        try:
            dev = self._open()
        except Exception as e:
            if str(e) != self._why:
                self._why = str(e)
                print("POD HD500: not there (%s) - waiting for it" % e, flush=True)
            time.sleep(1.0)
            return
        self._why = None
        print("POD HD500: on USB", flush=True)
        self._attach(dev)

    def _drop(self):
        """The unit has gone (switched off, unplugged): let go of it and wait for it to come back."""
        dev, self.dev, self._lost = self.dev, None, False
        try:
            dev.close()
        except Exception:
            pass
        while not self.jobs.empty():
            try:
                self.jobs.get_nowait()
            except queue.Empty:
                break
        with self.lock:
            self.task, self.pedals, self.dirty, self._resync_at = None, {}, False, None
        self._set_pod("off")
        print("POD HD500: gone", flush=True)

    def _req(self, op, args=(), want=None, timeout=2.0, data=b""):
        m = self.dev.request(op, args, want=want, timeout=timeout, data=data)
        for extra in getattr(m, "extra", []):
            self._handle(extra)
        return m

    def _startup(self):
        """Read everything from the unit. A POD that has just been switched on is on USB before it answers
        (it is still starting and sends its own messages meanwhile), so the loop calls this until it works."""
        try:
            for m in self.dev.drain(0.3):
                self._handle(m)
            self._read_unit()
        except Exception:
            if not self._lost:
                time.sleep(1.0)
            return
        self._set_pod("on")
        if self._open:
            print("POD HD500: answering", flush=True)
        if self.disk and self.allow_store and not self._has_original():      # before anything can be saved to the unit
            with self.lock:
                self.task = {"name": "Making the safety backup", "done": 0, "total": 512}
            self._backup()

    def _read_unit(self):
        self.setlist = self._req(0x21, [9], want=0x22).args[2]
        self.preset = self._req(0x21, [8], want=0x22).args[2]
        for i in range(8):
            m = self._req(0x28, [i], want=0x29)
            self.setlists[i] = struct.pack("<4I", *m.args[1:5]).decode("latin1").rstrip()
        self._read_edit_buffer()
        stored = self._req(0x00, [(self.setlist << 16) | self.preset], want=0x01).data
        with self.lock:
            self.dirty = bytes(self.buf) != stored
            self.names[self.setlist][self.preset] = tone_name(stored)

    def _read_edit_buffer(self):
        data = self._req(0x00, [EDIT], want=0x01).data
        with self.lock:
            self.buf = bytearray(data)
            self._publish_needed = True

    def _handle(self, m):
        a = m.args
        with self.lock:
            if m.op == 0x01 and len(m.data) == 0x1000:            # pushed after a preset change
                self.buf = bytearray(m.data)
                self.dirty = False
            elif m.op == 0x13 and len(a) >= 3:
                patch.set_enabled(self.buf, a[1], a[2])
                self.dirty = True
            elif m.op in (0x2D, 0x2E, 0x2F) and len(a) >= 5:
                patch.set_param(self.buf, a[1], a[3], w2f(a[4]) if a[2] == 1 else a[4], a[2] == 1, m.op - 0x2D)
                self.dirty = True
            elif m.op == 0x11 and len(a) >= 3:
                patch.set_model(self.buf, a[1], a[2])
                self.dirty = True
                self._resync_at = time.time() + 0.25
            elif m.op == 0x16 and len(a) >= 4:
                patch.set_sys(self.buf, a[2], w2f(a[3]) if a[1] == 1 else a[3])
                self.dirty = True
            elif m.op == 0x14 and len(a) >= 3:
                patch.set_tempo_sync(self.buf, a[1], a[2])
                self._resync_at = time.time() + 0.25
            elif m.op == 0x30 and len(a) >= 5:
                patch.set_controller(self.buf, a[1], a[3], a[4])
            elif m.op == 0x27 and a:
                self.preset = a[0]
            elif m.op == 0x2C and a:
                self.setlist = a[0]
            elif m.op == 0x35 and len(a) >= 3:
                self.pedals[str(a[1])] = round(w2f(a[2]), 3)
            else:
                return
            self._publish_needed = True

    def trace_after(self, n=0):
        """Messages received from the device after trace number n: {"last": N, "messages": [[n, unix time, text], ...]}."""
        items = [list(t) for t in list(self.trace) if t[0] > n]
        return {"last": self._trace_n, "messages": items}

    def snapshot(self, globals_to=0x40, wait=60):
        """For protocol work: what can be read from the device right now - the edit buffer as it is in the unit
        and globals 0 .. globals_to-1 (None where the unit does not answer). Reads only; takes a few seconds,
        during which commands wait. GET /api/snapshot."""
        done, out = threading.Event(), {}
        if not self.ready:
            return {"error": "the POD HD500 is not there"}

        def job():
            try:
                out["tone"] = self._req(0x00, [EDIT], want=0x01).data.hex()
                out["globals"] = {}
                for i in range(globals_to):
                    try:
                        out["globals"]["%02x" % i] = list(self._req(0x21, [i], want=0x22, timeout=0.3).args)
                    except Exception:
                        out["globals"]["%02x" % i] = None
            except Exception as e:
                out["error"] = str(e)
            done.set()
        self.jobs.put(job)
        done.wait(wait)
        return out

    # ---- state out ----------------------------------------------------------
    def state(self):
        with self.lock:
            self._version += 1
            return {
                "version": self._version, "bridge_version": versions.BRIDGE, "ui_version": versions.UI, "protocol": versions.PROTOCOL,
                "mode": self.mode, "connected": True, "pod": self.pod, "ready": self.ready, "allow_store": self.allow_store,
                "backups": self.backups, "tones": self._tone_list, "message_n": self.message_n,
                "setlist": self.setlist, "preset": self.preset, "setlists": self.setlists, "names": self.names,
                "dirty": self.dirty, "pedals": self.pedals, "task": self.task, "message": self.message,
                "error": self.last_error, "layout": patch.fx_layout(self.buf), "patch": patch.decode(bytes(self.buf)),
            }

    def subscribe(self):
        q = queue.Queue(maxsize=4)
        with self.lock:
            self.subs.append(q)
        return q

    def unsubscribe(self, q):
        with self.lock:
            if q in self.subs:
                self.subs.remove(q)

    def _publish(self):
        payload = json.dumps(self.state())
        with self.lock:
            subs = list(self.subs)
        for q in subs:
            try:
                while q.qsize() >= 3:
                    q.get_nowait()
                q.put_nowait(payload)
            except (queue.Full, queue.Empty):
                pass

    # ---- commands from the UI ----------------------------------------------
    def command(self, c):
        """Apply one UI command: edit the local mirror now, queue the device message."""
        op = c.get("op")
        fn = getattr(self, "cmd_" + str(op), None)
        if fn is None:
            raise ValueError("unknown command %r" % op)
        with self.lock:
            if not self.ready:
                raise ValueError("The POD HD500 is still starting" if self.pod == "starting" else "The POD HD500 is off, or not plugged into the bridge")
            self.last_error = ""
            out = fn(c)
            self._publish_needed = True
        if callable(out):                     # the command waits for the device: done here, without the lock
            out = out()
            self._publish_needed = True
        return dict(out or {}, ok=True)

    def _do(self, fn, timeout=12.0):
        """Queue fn for the worker thread. -> a function that waits for it and returns its result or raises its error."""
        done, out = threading.Event(), {}

        def job():
            try:
                out["result"] = fn()
            except Exception as e:
                out["error"] = str(e) or type(e).__name__
            finally:
                done.set()
        self.jobs.put(job)

        def wait():
            if not done.wait(timeout):
                raise ValueError("The POD did not answer in time")
            if "error" in out:
                raise ValueError(out["error"])
            return out.get("result")
        return wait

    def _say(self, text):
        with self.lock:
            self.message, self.message_n = text, self.message_n + 1
            self._publish_needed = True

    def _send(self, op, args, resync=None):
        self.jobs.put(lambda: self.dev.send(op, args))
        if resync:
            self.jobs.put(lambda: setattr(self, "_resync_at", time.time() + resync))

    def _write_buffer(self):
        data = bytes(self.buf)
        self.jobs.put(lambda: self._req(0x02, [EDIT], want=0x03, timeout=3.0, data=data))

    def cmd_select(self, c):
        s, p = int(c.get("setlist", self.setlist)), int(c["preset"])
        if not (0 <= s < 8 and 0 <= p < 64):
            raise ValueError("preset out of range")
        if s != self.setlist:
            self._send(0x20, [0, 9, s])
        self._send(0x20, [0, 8, p])

    def cmd_enable(self, c):
        patch.set_enabled(self.buf, int(c["slot"]), bool(c["on"]))
        self.dirty = True
        self._send(0x13, [0, int(c["slot"]), 1 if c["on"] else 0])

    def cmd_param(self, c):
        slot, pid, isf = int(c["slot"]), int(c["id"]), bool(c.get("float", True))
        field = {"value": 0, "heel": 1, "toe": 2}[c.get("field", "value")]
        v = float(c["value"]) if isf else int(c["value"])
        if isf:
            v = max(0.0, min(1.0, v))
        if not patch.set_param(self.buf, slot, pid, v, isf, field):
            raise ValueError("slot %d has no parameter 0x%08x" % (slot, pid))
        self.dirty = True
        self._send(0x2D + field, [0, slot, 1 if isf else 0, pid, f2w(v) if isf else v])

    def cmd_controller(self, c):
        slot, pid, ctl = int(c["slot"]), int(c["id"]), int(c["controller"])
        patch.set_controller(self.buf, slot, pid, ctl)
        self.dirty = True
        self._send(0x30, [0, slot, 0, pid, ctl], resync=0.3)

    def cmd_model(self, c):
        slot, model = int(c["slot"]), int(c["model"])
        patch.set_model(self.buf, slot, model)
        self.dirty = True
        self._send(0x11, [0, slot, model], resync=0.3)

    def cmd_sys(self, c):
        pid = int(c["id"])
        isf = patch.catalog()["_sys"][pid]["type"] == "float"
        v = float(c["value"]) if isf else int(c["value"])
        patch.set_sys(self.buf, pid, v)
        self.dirty = True
        self._send(0x16, [0, 1 if isf else 0, pid, f2w(v) if isf else v])

    def cmd_tempo(self, c):
        self.cmd_sys({"id": 0x17, "value": max(30.0, min(240.0, float(c["bpm"])))})
        self._resync_at = time.time() + 0.4          # synced delay times follow the tempo

    def cmd_tempo_sync(self, c):
        patch.set_tempo_sync(self.buf, int(c["slot"]), int(c["note"]))
        self.dirty = True
        self._send(0x14, [0, int(c["slot"]), int(c["note"])], resync=0.3)

    def cmd_move(self, c):
        patch.move_fx(self.buf, int(c["fx"]), c["zone"], int(c["index"]))
        self.dirty = True
        self._write_buffer()

    def cmd_amp_position(self, c):
        patch.set_amp_position(self.buf, c["position"])
        self.dirty = True
        self._write_buffer()

    def cmd_footswitch(self, c):
        patch.set_footswitch(self.buf, int(c["slot"]), int(c["fs"]))
        self.dirty = True
        self._write_buffer()

    def cmd_rename(self, c):
        patch.set_name(self.buf, str(c["name"]))
        self.dirty = True
        self._write_buffer()

    def cmd_refresh(self, c):
        self.jobs.put(self._read_edit_buffer)

    def cmd_reload(self, c):
        """Discard edits: reselect the current preset."""
        self._send(0x20, [0, 8, self.preset])

    # ---- backups -------------------------------------------------------------
    def _has_original(self):
        return any(b["original"] for b in self.backups)

    def _scan_backups(self):
        """The backups that can be restored from, the safety backup first: [{"id", "when" (unix time), "original"}]."""
        found = [] if self.disk else [{"id": ORIGINAL, "when": None, "original": True}]
        for d in sorted(os.listdir(BACKUPS), reverse=True) if os.path.isdir(BACKUPS) else []:
            index = os.path.join(BACKUPS, d, "index.json")
            if d.endswith(".partial") or not os.path.isfile(index) or (d == ORIGINAL and not self.disk):
                continue
            try:
                when = json.load(open(index)).get("made") or time.mktime(time.strptime(d, "%Y-%m-%d_%H%M%S"))
            except ValueError:
                when = None
            found.append({"id": d, "when": when, "original": d == ORIGINAL})
        found.sort(key=lambda b: not b["original"])
        with self.lock:
            self.backups = found

    def cmd_backup(self, c):
        if self.task:
            raise ValueError("a task is already running")
        self.task = {"name": "Backing up presets" if self._has_original() else "Making the safety backup", "done": 0, "total": 512}
        self.jobs.put(self._backup)

    def _backup(self):
        """Read all 512 stored presets into a new folder under backups/. The first one ever made on this bridge becomes
        backups/original, the safety backup: its files are made read-only and no code here writes to it again."""
        original = self.disk and not os.path.exists(os.path.join(BACKUPS, ORIGINAL))
        stamp = time.strftime("%Y-%m-%d_%H%M%S")
        final = os.path.join(BACKUPS, ORIGINAL if original else stamp)
        out, index = final + ".partial", []
        try:
            shutil.rmtree(out, ignore_errors=True)
            os.makedirs(out)
            for s in range(8):
                for p in range(64):
                    data = self._req(0x00, [(s << 16) | p], want=0x01).data
                    with open(os.path.join(out, PRESET_FILE % (s, p)), "wb") as f:
                        f.write(data)
                    index.append({"setlist": s, "setlist_name": self.setlists[s], "preset": p, "slot": slot_label(p),
                                  "name": tone_name(data), "sha1": hashlib.sha1(data).hexdigest()})
                    with self.lock:
                        self.names[s][p] = tone_name(data)
                        self.task["done"] += 1
                    if p % 8 == 7:
                        self._publish()
            with open(os.path.join(out, "index.json"), "w") as f:
                json.dump({"made": time.time(), "original": original, "setlists": self.setlists, "presets": index}, f, indent=1)
            if original:
                for name in os.listdir(out):
                    os.chmod(os.path.join(out, name), stat.S_IRUSR | stat.S_IRGRP | stat.S_IROTH)
            os.rename(out, final)
            if original:
                os.chmod(final, stat.S_IRUSR | stat.S_IXUSR | stat.S_IRGRP | stat.S_IXGRP | stat.S_IROTH | stat.S_IXOTH)
            text = "Safety backup made (512 presets). It stays as it is from now on." if original else "Backup saved to backups/%s (512 presets)" % stamp
        except Exception as e:
            shutil.rmtree(out, ignore_errors=True)
            text = "Backup failed: %s" % e
        with self.lock:
            self.task = None
        self._scan_backups()
        self._say(text)

    def _backup_reader(self, bid):
        """-> read(s, p) giving the 0x1000 bytes of one preset in backup bid, checked against the backup's own list."""
        if bid == ORIGINAL and not self.disk:
            return lambda s, p: open(self._library[s][p], "rb").read()
        folder = os.path.join(BACKUPS, bid)
        sums = {(e["setlist"], e["preset"]): e.get("sha1") for e in json.load(open(os.path.join(folder, "index.json")))["presets"]}

        def read(s, p):
            with open(os.path.join(folder, PRESET_FILE % (s, p)), "rb") as f:
                data = f.read()
            if len(data) != 0x1000 or sums.get((s, p)) not in (None, hashlib.sha1(data).hexdigest()):
                raise IOError("the backup file for set list %d, %s is damaged" % (s + 1, slot_label(p)))
            return data
        return read

    def _keep_replaced(self, s, p, old):
        if not self.disk:
            return
        folder = os.path.join(BACKUPS, REPLACED)
        os.makedirs(folder, exist_ok=True)
        with open(os.path.join(folder, time.strftime("%Y-%m-%d_%H%M%S_") + PRESET_FILE % (s, p)), "wb") as f:
            f.write(old)
        for name in sorted(os.listdir(folder))[:-REPLACED_KEEP]:
            os.remove(os.path.join(folder, name))

    # ---- stored presets: the only code that writes them (worker thread) ---------
    def _need_store(self):
        if not self.allow_store:
            raise ValueError("Saving to the POD is switched off on this bridge (--no-store)")
        if self.task:
            raise ValueError("Busy: %s. Try again when it is done." % self.task["name"].lower())
        if not self._has_original():
            raise ValueError("There is no safety backup of the POD yet. Make one in Setup first.")

    def _put(self, s, p, data):
        """Make stored preset (s, p) hold data. What was there is kept in backups/replaced, and the unit is read back
        afterwards. -> False when it held exactly this already (nothing is written then)."""
        index = (s << 16) | p
        old = self._req(0x00, [index], want=0x01).data
        if old == data:
            return False
        self._keep_replaced(s, p, old)
        status = self._req(0x02, [index], want=0x03, timeout=10.0, data=data).args
        if not status or status[0] != 0:
            raise IOError("the POD refused to store %s (status %r)" % (slot_label(p), list(status)))
        if self._req(0x00, [index], want=0x01).data != data:
            raise IOError("the POD does not hold what was sent to %s" % slot_label(p))
        with self.lock:
            self.names[s][p] = tone_name(data)
        return True

    def _rename(self, name):
        name = str(name or "").strip()[:16]
        if name and name != tone_name(self.buf):
            patch.set_name(self.buf, name)
            self.dirty = True
            self._write_buffer()

    def cmd_store(self, c):
        """Save what the POD plays now as a stored preset: the current one, or {"setlist", "preset"}. {"name"} renames
        it first. Saved somewhere else, the POD then switches to that preset."""
        self._need_store()
        s, p = int(c.get("setlist", self.setlist)), int(c.get("preset", self.preset))
        if not (0 <= s < 8 and 0 <= p < 64):
            raise ValueError("preset out of range")
        self._rename(c.get("name"))
        return self._do(lambda: self._store(s, p))

    def _store(self, s, p):
        data = self._req(0x00, [EDIT], want=0x01).data          # from the unit itself, not our copy of it
        self._put(s, p, data)
        with self.lock:
            self.buf = bytearray(data)
            here = (s, p) == (self.setlist, self.preset)
            if here:
                self.dirty = False
        if not here:
            if s != self.setlist:
                self.dev.send(0x20, [0, 9, s])
            self.dev.send(0x20, [0, 8, p])
        return {"setlist": s, "preset": p, "name": tone_name(data)}

    def cmd_restore(self, c):
        """Write presets from a backup back to the POD: {"backup": id, "scope": "preset" | "setlist" | "all"} for the
        current preset / set list or {"setlist", "preset"}. Presets that already match are left alone."""
        self._need_store()
        bid, scope = str(c.get("backup", ORIGINAL)), c.get("scope", "preset")
        if bid not in [b["id"] for b in self.backups]:
            raise ValueError("no such backup")
        s, p = int(c.get("setlist", self.setlist)), int(c.get("preset", self.preset))
        if not (0 <= s < 8 and 0 <= p < 64) or scope not in ("preset", "setlist", "all"):
            raise ValueError("nothing like that to restore")
        slots = [(s, p)] if scope == "preset" else [(a, q) for a in (range(8) if scope == "all" else [s]) for q in range(64)]
        self.task = {"name": "Restoring presets", "done": 0, "total": len(slots)}
        self.jobs.put(lambda: self._restore(bid, slots))

    def _restore(self, bid, slots):
        written = 0
        try:
            read = self._backup_reader(bid)
            for s, p in slots:
                written += self._put(s, p, read(s, p))
                with self.lock:
                    self.task["done"] += 1
                if self.task["done"] % 8 == 0:
                    self._publish()
            if (self.setlist, self.preset) in slots:              # load it: what plays is the restored preset
                self.dev.send(0x20, [0, 8, self.preset])
            what = "%s %s" % (self.setlists[slots[0][0]], slot_label(slots[0][1])) if len(slots) == 1 else "%d presets" % len(slots)
            text = "Restored %s from the backup (%s)" % (what, "%d rewritten, the others were the same already" % written if len(slots) > 1
                                                         else "rewritten" if written else "it was the same already")
        except Exception as e:
            text = "Restore stopped after %d of %d presets: %s" % (self.task["done"], len(slots), e)
        with self.lock:
            self.task = None
        self._say(text)

    # ---- "My tones": copies of the edit buffer kept on the bridge ------------------
    def _scan_tones(self):
        if self.disk and os.path.isdir(TONES):
            for name in os.listdir(TONES):
                path = os.path.join(TONES, name)
                if name.endswith(".bin") and os.path.getsize(path) == 0x1000:
                    with open(path, "rb") as f:
                        self.tones[name[:-4]] = {"name": tone_name(f.read(16)), "saved": os.path.getmtime(path)}
        self._list_tones()

    def _list_tones(self):
        with self.lock:
            self._tone_list = sorted(({"id": k, "name": v["name"], "saved": v["saved"]} for k, v in self.tones.items()),
                                     key=lambda t: -t["saved"])
            self._publish_needed = True

    def _tone_data(self, tid):
        if tid not in self.tones:
            raise ValueError("That tone is not there any more")
        if not self.disk:
            return self.tones[tid]["data"]
        with open(os.path.join(TONES, tid + ".bin"), "rb") as f:
            return f.read()

    def cmd_tone_save(self, c):
        """Keep a copy of what the POD plays now under "My tones"; {"name"} names the copy. Nothing on the POD changes."""
        name = str(c.get("name") or "").strip()[:16]
        return self._do(lambda: self._tone_save(name))

    def _tone_save(self, name):
        data = bytearray(self._req(0x00, [EDIT], want=0x01).data)
        if name:
            patch.set_name(data, name)
        data = bytes(data)
        tid, entry = "t%x" % int(time.time() * 1000), {"name": tone_name(data), "saved": time.time()}
        if self.disk:
            os.makedirs(TONES, exist_ok=True)
            with open(os.path.join(TONES, tid + ".bin"), "wb") as f:
                f.write(data)
        else:
            entry["data"] = data
        self.tones[tid] = entry
        self._list_tones()
        return {"id": tid, "name": entry["name"]}

    def cmd_tone_load(self, c):
        """Put one of "My tones" into the edit buffer. The stored preset stays as it is until it is saved."""
        self.buf = bytearray(self._tone_data(str(c["id"])))
        self.dirty = True
        self._write_buffer()
        self._resync_at = time.time() + 0.5

    def cmd_tone_delete(self, c):
        tid = str(c["id"])
        self._tone_data(tid)
        if self.disk:
            os.remove(os.path.join(TONES, tid + ".bin"))
        del self.tones[tid]
        self._list_tones()
