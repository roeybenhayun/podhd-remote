#!/usr/bin/python3
"""Probe harness: sniff *and* inject GBCI messages through the running editor.

Attaches lldb to POD HD500 Edit, logs every GBCI message in both directions
(auto-continuing breakpoints) and accepts commands that make the editor's own
L6GBCIComm object send messages we choose. The editor is used as a proxy to the
device, so nothing below the app (kext, USB framing) has to be understood yet.

Run with the Command Line Tools python (the one lldb is built against):

    /usr/bin/python3 research/tools/podprobe.py research/captures/NAME.jsonl [--raw]

Commands are JSON lines appended to <log>.cmd (see research/tools/podcmd.py):
    {"id": 1, "cmd": "send", "op": 0, "args": [0]}       SendGBCIMsg(op, args)
    {"id": 2, "cmd": "read", "addr": 123, "n": 64}       read process memory
    {"id": 3, "cmd": "expr", "e": "(int)getpid()"}       evaluate C expression
    {"id": 4, "cmd": "info"}                             object addresses
Replies are written to the log as {"dir": "reply", "id": ...}.

Hook points:
  out  L6GBCIComm::SendGBCIMsg(this, uchar op, uint *args, uint nargs, void *data)
  in   L6GBCIComm::L6SPICallback_static(uchar src, uchar type, ushort nwords, uint *words, void *ctx)
  raw  (--raw) L6DrvMsgProxy::SendMsg / SendGetMsg / DMSCallback_static
"""
import json
import os
import signal
import struct
import subprocess
import sys
import time

sys.path.insert(0, subprocess.check_output(["lldb", "-P"]).decode().strip())
import lldb  # noqa: E402

APP = "POD HD500 Edit"
TONE_SIZE = 0x1000
FAPPSHELL_IVAR_OFFSET = 24  # PODX4EditAppDelegate.fAppShell

out_path = sys.argv[1] if len(sys.argv) > 1 else "gbci.jsonl"
cmd_path = out_path + ".cmd"
raw_layer = "--raw" in sys.argv

stop = False


def _sig(*_):
    global stop
    stop = True


signal.signal(signal.SIGINT, _sig)
signal.signal(signal.SIGTERM, _sig)

dbg = lldb.SBDebugger.Create()
dbg.SetAsync(True)
target = dbg.CreateTarget("")
listener = dbg.GetListener()
err = lldb.SBError()
process = target.AttachToProcessWithName(listener, APP, False, err)
if not err.Success() or not process.IsValid():
    raise SystemExit("attach failed: %s" % err.GetCString())

log = open(out_path, "a")
nrec = 0


def emit(rec):
    global nrec
    rec.setdefault("t", round(time.time(), 4))
    log.write(json.dumps(rec) + "\n")
    log.flush()
    nrec += 1


def mem(addr, n):
    if not addr or not n:
        return b""
    e = lldb.SBError()
    data = process.ReadMemory(addr, n, e)
    return data if e.Success() else b""


def reg(frame, name):
    return frame.FindRegister(name).GetValueAsUnsigned()


def words(b):
    return list(struct.unpack("<%dI" % (len(b) // 4), b[: len(b) // 4 * 4]))


def bufs(count, pptr, plen):
    count = min(count, 8)
    ptrs = struct.unpack("<%dQ" % count, mem(pptr, 8 * count)) if count else ()
    lens = struct.unpack("<%dI" % count, mem(plen, 4 * count)) if count else ()
    return [mem(p, min(n, 0x2000)).hex() for p, n in zip(ptrs, lens)]


def handle_bp(kind, frame):
    rec = {"dir": kind}
    if kind == "send":
        this, op = reg(frame, "rdi"), reg(frame, "rsi") & 0xFF
        nargs = reg(frame, "rcx") & 0xFFFFFFFF
        hdr = mem(this + 0x10, 0x11)
        rec.update(op=op, args=words(mem(reg(frame, "rdx"), 4 * min(nargs, 64))),
                   id10=hdr[0], id11=hdr[1], seq20=hdr[0x10])
        if op == 2:
            rec["data"] = mem(reg(frame, "r8"), TONE_SIZE).hex()
    elif kind == "recv":
        n = reg(frame, "rdx") & 0xFFFF
        w = words(mem(reg(frame, "rcx"), 4 * n))
        rec.update(src=reg(frame, "rdi") & 0xFF, type=reg(frame, "rsi") & 0xFF, nwords=n)
        if w:
            rec.update(op=w[0] >> 24, w0="%08x" % w[0])
            if n > 64:  # big payload (tone dump): keep as hex
                rec["data"] = struct.pack("<%dI" % (n - 1), *w[1:]).hex()
            else:
                rec["args"] = w[1:]
    elif kind in ("drv_send", "drv_sendget"):
        rec.update(msg=reg(frame, "rsi") & 0xFFFFFFFF,
                   bufs=bufs(reg(frame, "rdx") & 0xFFFFFFFF, reg(frame, "rcx"), reg(frame, "r8")))
    elif kind == "drv_cb":
        rec.update(msg=reg(frame, "rdi") & 0xFFFFFFFF,
                   bufs=bufs(reg(frame, "rdx") & 0xFFFFFFFF, reg(frame, "rcx"), reg(frame, "r8")))
    return rec


bp_kind = {}


def service_stop():
    """Log every thread that is sitting on one of our breakpoints."""
    for th in process:
        if th.GetStopReason() == lldb.eStopReasonBreakpoint:
            kind = bp_kind.get(th.GetStopReasonDataAtIndex(0))
            if kind:
                try:
                    emit(handle_bp(kind, th.GetFrameAtIndex(0)))
                except Exception as e:  # never leave the app frozen
                    print("handler error:", e, flush=True)


def pump(until_stopped=False, timeout=120.0):
    """Drain process events. Returns the last state seen."""
    ev = lldb.SBEvent()
    t0 = time.time()
    state = None
    while True:
        if listener.GetNextEvent(ev):
            if lldb.SBProcess.EventIsProcessEvent(ev):
                state = lldb.SBProcess.GetStateFromEvent(ev)
                if state in (lldb.eStateExited, lldb.eStateDetached, lldb.eStateCrashed):
                    return state
                if state == lldb.eStateStopped:
                    if lldb.SBProcess.GetRestartedFromEvent(ev):
                        continue
                    service_stop()
                    return state
            continue
        if not until_stopped or time.time() - t0 > timeout or stop:
            return state
        # The initial attach stop is not always delivered as an event to this
        # listener; fall back to polling the process state.
        if process.GetState() == lldb.eStateStopped:
            service_stop()
            return lldb.eStateStopped
        time.sleep(0.005)


# Attaching takes ~15 s: this lldb predates the OS and reads every system
# library out of the process's memory.
if pump(until_stopped=True) != lldb.eStateStopped:
    process.Detach()
    raise SystemExit("process did not stop after attach")


def sym_addr(name):
    for sc in target.FindFunctions(name):
        sym = sc.GetSymbol()
        if sym.IsValid() and sym.GetName().startswith(name + "("):
            return sym.GetStartAddress().GetLoadAddress(target)
    raise SystemExit("symbol not found: " + name)


HOOKS = {"send": "L6GBCIComm::SendGBCIMsg", "recv": "L6GBCIComm::L6SPICallback_static"}
if raw_layer:
    HOOKS.update(drv_send="L6DrvMsgProxy::SendMsg", drv_sendget="L6DrvMsgProxy::SendGetMsg",
                 drv_cb="L6DrvMsgProxy::DMSCallback_static")
for kind, name in HOOKS.items():
    a = sym_addr(name)
    bp_kind[target.BreakpointCreateByAddress(a).GetID()] = kind
    print("hook %-11s %s @ 0x%x" % (kind, name, a), flush=True)

SEND_FN = sym_addr("L6GBCIComm::SendGBCIMsg")


def evaluate(expr, timeout_s=5):
    """Run a C/ObjC expression on the main thread. Process must be stopped."""
    opts = lldb.SBExpressionOptions()
    opts.SetIgnoreBreakpoints(True)
    opts.SetUnwindOnError(True)
    opts.SetTryAllThreads(True)
    opts.SetTimeoutInMicroSeconds(int(timeout_s * 1e6))
    opts.SetLanguage(lldb.eLanguageTypeObjC_plus_plus)
    frame = process.GetThreadAtIndex(0).GetFrameAtIndex(0)
    v = frame.EvaluateExpression(expr, opts)
    if v.GetError().Fail():
        raise RuntimeError(v.GetError().GetCString())
    return v.GetValueAsUnsigned()


def find_gbci():
    """PODX4EditAppDelegate.fAppShell -> embedded L6GBCIComm (found by vtable)."""
    # No ObjC type info in this lldb, so go through the runtime by hand.
    msg = "((void *(*)(void *, void *))objc_msgSend)"
    delegate = evaluate(
        '%s(%s((void *)objc_getClass("NSApplication"), (void *)sel_registerName("sharedApplication")),'
        ' (void *)sel_registerName("delegate"))' % (msg, msg))
    shell = struct.unpack("<Q", mem(delegate + FAPPSHELL_IVAR_OFFSET, 8))[0]
    vt = None
    for sc in target.FindSymbols("vtable for L6GBCIComm"):
        vt = sc.GetSymbol().GetStartAddress().GetLoadAddress(target) + 0x10
    blob = mem(shell, 0x400)
    for off in range(0, len(blob) - 7, 8):
        if struct.unpack_from("<Q", blob, off)[0] == vt:
            return delegate, shell, shell + off
    raise RuntimeError("L6GBCIComm not found in app shell")


try:
    DELEGATE, SHELL, GBCI = find_gbci()
    print("delegate 0x%x  appshell 0x%x  gbci 0x%x" % (DELEGATE, SHELL, GBCI), flush=True)
except Exception as e:
    DELEGATE = SHELL = GBCI = 0
    print("WARNING: could not locate L6GBCIComm:", e, flush=True)


def run_command(c):
    kind = c.get("cmd")
    if kind == "send":
        args = [int(a) & 0xFFFFFFFF for a in c.get("args", [])]
        arr = ", ".join("%uU" % a for a in args) or "0U"
        expr = ("unsigned int $a%d[%d] = {%s}; "
                "((int (*)(void *, unsigned char, const unsigned int *, unsigned int, const void *))0x%x)"
                "((void *)0x%x, (unsigned char)%d, $a%d, %dU, (const void *)0)"
                % (c["id"], max(len(args), 1), arr, SEND_FN, GBCI, c["op"], c["id"], len(args)))
        hdr = mem(GBCI + 0x10, 0x11)
        emit({"dir": "inject", "id": c["id"], "op": c["op"], "args": args,
              "id10": hdr[0], "id11": hdr[1], "seq20": hdr[0x10]})
        return {"ret": evaluate(expr) & 0xFFFFFFFF}
    if kind == "read":
        return {"data": mem(int(c["addr"]), int(c["n"])).hex()}
    if kind == "expr":
        return {"ret": evaluate(c["e"], c.get("timeout", 5))}
    if kind == "info":
        slide = target.GetModuleAtIndex(0).GetObjectFileHeaderAddress().GetLoadAddress(target) - 0x100000000
        return {"delegate": DELEGATE, "appshell": SHELL, "gbci": GBCI, "slide": slide,
                "pid": process.GetProcessID()}
    raise ValueError("unknown cmd %r" % kind)


open(cmd_path, "a").close()
cmd_off = os.path.getsize(cmd_path)

process.Continue()
print("attached to pid %d, logging to %s, commands via %s" % (process.GetProcessID(), out_path, cmd_path),
      flush=True)

while not stop:
    state = pump()
    if state in (lldb.eStateExited, lldb.eStateDetached, lldb.eStateCrashed):
        print("process went away (state %d)" % state, flush=True)
        break
    if state == lldb.eStateStopped:
        process.Continue()
        continue
    # idle: any new commands?
    if os.path.getsize(cmd_path) > cmd_off:
        with open(cmd_path) as f:
            f.seek(cmd_off)
            chunk = f.read()
        if not chunk.endswith("\n"):
            time.sleep(0.01)
            continue
        cmd_off += len(chunk.encode())
        cmds = [json.loads(l) for l in chunk.splitlines() if l.strip()]
        process.Stop()
        if pump(until_stopped=True, timeout=10) != lldb.eStateStopped:
            print("could not stop process for command", flush=True)
            continue
        for c in cmds:
            try:
                res = run_command(c)
                emit(dict({"dir": "reply", "id": c.get("id"), "ok": True}, **res))
            except Exception as e:
                emit({"dir": "reply", "id": c.get("id"), "ok": False, "error": str(e)})
        process.Continue()
        continue
    time.sleep(0.005)

if process.IsValid() and process.GetState() not in (lldb.eStateExited, lldb.eStateDetached):
    process.Detach()
log.close()
print("detached, %d records" % nrec, flush=True)
