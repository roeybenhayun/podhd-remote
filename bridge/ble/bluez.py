"""Linux backend of the bridge's Bluetooth LE link: the same GATT service as macos.py's CoreBluetooth
Peripheral, offered through BlueZ (bluetoothd) over D-Bus - plus pairing, which only this backend has.

Needs: bluetoothd 5.48 or newer running, python3-dbus and python3-gi (both part of Ubuntu 18.04 /
JetPack 4), and the user in group "bluetooth" (D-Bus policy of org.bluez). Python 3.6.

Pairing (docs/link-protocol.md, journal 21):
  - RX only accepts writes over an encrypted link, and only from a device that paired while pairing
    was open. The bridge has no screen or keys, so pairing is "Just Works": it encrypts and it binds
    the phone to the bridge, but whoever is near while pairing is open can pair.
  - Pairing is open while no device is paired, for BOOT_PAIR_S after the bridge box is switched on,
    and for PAIR_S after a paired phone asks ({"op":"pairing"}) or after `bridge.sh pair`.
  - The INFO characteristic tells an unpaired phone that pairing is wanted and whether it is open.
  - The adapter takes one connection. A device that connects and does not pair is disconnected
    after UNPAIRED_S (UNPAIRED_OPEN_S while pairing is open), so it cannot keep the paired phone out.

What BlueZ does not tell a GATT server at this version (5.48):
  - the ATT MTU of the connection. Notifications longer than MTU - 3 are cut off silently, so the
    phone reports its MTU in a {"op":"link","mtu":N} message as its first write; until then, or with
    an older phone app, chunks are 20 bytes. Newer BlueZ passes "mtu" with every write and that is
    used when present.
  - who subscribed, and for a paired phone not even that it did: bluetoothd remembers the
    subscription of a paired device and calls StartNotify once, not once per connection. So the
    "phone is there" signal is its first write of a connection, not StartNotify.
  - whether a notification has left. Sending is paced instead (PACE_BYTES_PER_S).
"""
import collections
import os
import threading
import time

import dbus
import dbus.mainloop.glib
import dbus.service
from gi.repository import GLib

from bridge.ble.link import SERVICE_UUID, RX_UUID, TX_UUID, INFO_UUID, DEVICE_NAME, Chunker

BLUEZ = "org.bluez"
OM = "org.freedesktop.DBus.ObjectManager"
PROPS = "org.freedesktop.DBus.Properties"
GATT_SERVICE, GATT_CHRC = "org.bluez.GattService1", "org.bluez.GattCharacteristic1"
ADAPTER, DEVICE, AGENT = "org.bluez.Adapter1", "org.bluez.Device1", "org.bluez.Agent1"
BASE = "/org/podhd500"
DEFAULT_MTU = 23
MTU_WAIT_S = 1.0                 # after a phone's first write: how long to wait for its MTU before sending 20-byte chunks
PACE_BYTES_PER_S = 40000         # upper bound for what is handed to bluetoothd, so a stalled link does not pile up old states
BOOT_PAIR_S = 180                # pairing is open this long after the bridge box is switched on
PAIR_S = 180                     # ... and this long after it is opened by hand
UNPAIRED_S, UNPAIRED_OPEN_S = 20, 90   # an unpaired device may stay connected this long (pairing closed / open): there is one connection
PAIR_FLAG = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "pair-now")   # touched by `bridge.sh pair`


class Rejected(dbus.DBusException):
    _dbus_error_name = "org.bluez.Error.Rejected"


class _Object(dbus.service.Object):
    """A D-Bus object with one BlueZ interface and fixed properties."""
    IFACE = None

    def __init__(self, bus, path, props):
        self.path, self._props = dbus.ObjectPath(path), props
        dbus.service.Object.__init__(self, bus, path)

    def managed(self):
        return {self.IFACE: self._props}

    @dbus.service.method(PROPS, in_signature="s", out_signature="a{sv}")
    def GetAll(self, interface):
        return self._props if interface == self.IFACE else {}


class _Service(_Object):
    IFACE = GATT_SERVICE


class _Rx(_Object):
    IFACE = GATT_CHRC

    def __init__(self, bus, path, props, on_write):
        _Object.__init__(self, bus, path, props)
        self._on_write = on_write

    @dbus.service.method(GATT_CHRC, in_signature="aya{sv}", out_signature="", byte_arrays=True)
    def WriteValue(self, value, options):
        self._on_write(bytes(value), options)


class _Tx(_Object):
    IFACE = GATT_CHRC

    @dbus.service.method(GATT_CHRC, in_signature="", out_signature="")
    def StartNotify(self):
        pass

    @dbus.service.method(GATT_CHRC, in_signature="", out_signature="")
    def StopNotify(self):
        pass

    @dbus.service.signal(PROPS, signature="sa{sv}as")
    def PropertiesChanged(self, interface, changed, invalidated):
        pass

    def notify(self, data):                      # one notification; bluetoothd cuts it at MTU - 3
        self.PropertiesChanged(GATT_CHRC, {"Value": dbus.ByteArray(data)}, [])


class _Info(_Object):
    IFACE = GATT_CHRC

    def __init__(self, bus, path, props, value):
        _Object.__init__(self, bus, path, props)
        self._value = value

    @dbus.service.method(GATT_CHRC, in_signature="a{sv}", out_signature="ay")
    def ReadValue(self, options):
        return dbus.ByteArray(self._value()[int(options.get("offset", 0)):])


class _Application(dbus.service.Object):
    def __init__(self, bus, objects):
        self._objects = objects
        dbus.service.Object.__init__(self, bus, BASE)

    @dbus.service.method(OM, out_signature="a{oa{sa{sv}}}")
    def GetManagedObjects(self):
        return {o.path: o.managed() for o in self._objects}


class _Advertisement(_Object):
    IFACE = "org.bluez.LEAdvertisement1"

    @dbus.service.method("org.bluez.LEAdvertisement1", in_signature="", out_signature="")
    def Release(self):
        pass


class _Agent(dbus.service.Object):
    """Answers bluetoothd's pairing questions for a box without screen or keys: yes while pairing is open."""

    def __init__(self, bus, path, is_open):
        self._is_open = is_open
        dbus.service.Object.__init__(self, bus, path)

    def _decide(self):
        if not self._is_open():
            raise Rejected("pairing is closed")

    @dbus.service.method(AGENT, in_signature="o", out_signature="")
    def RequestAuthorization(self, device):
        self._decide()

    @dbus.service.method(AGENT, in_signature="ou", out_signature="")
    def RequestConfirmation(self, device, passkey):
        self._decide()

    @dbus.service.method(AGENT, in_signature="os", out_signature="")
    def AuthorizeService(self, device, uuid):
        pass

    @dbus.service.method(AGENT, in_signature="", out_signature="")
    def Cancel(self):
        pass

    @dbus.service.method(AGENT, in_signature="", out_signature="")
    def Release(self):
        pass


def _short(path):
    return str(path).rsplit("/", 1)[-1]


class Peripheral:
    """GATT server with one service: RX (write), TX (notify), INFO (read). Same interface as ble.Peripheral."""

    def __init__(self, on_chunk, on_subscribe, on_unsubscribe, name=DEVICE_NAME, log=print):
        self.on_chunk, self.on_subscribe, self.on_unsubscribe, self.name, self.log = on_chunk, on_subscribe, on_unsubscribe, name, log
        self.status = "starting"
        self.mtu = {}                          # device object path -> ATT MTU
        self._session, self._since = None, 0.0  # the paired phone that has written on its present connection
        self._trusted = set()                  # device paths: paired, and paired while pairing was open
        self._conn = set()                     # device paths: connected now
        self._names, self._refused = {}, set()
        self._pairable, self._pair_until = None, 0.0
        self._out = collections.OrderedDict()
        self._cv = threading.Condition()
        self._chunker = Chunker()

    @property
    def connected(self):
        s = self._session
        return s is not None and (s in self.mtu or time.time() - self._since > MTU_WAIT_S)

    def set_mtu(self, cid, mtu):
        try:
            mtu = int(mtu)
        except (TypeError, ValueError):
            return
        if 23 <= mtu <= 517 and self.mtu.get(cid) != mtu:
            self.mtu[cid] = mtu
            self.log("BLE: %s: %d bytes per packet" % (self._who(cid), mtu - 3))

    def open_pairing(self):
        """Let one more device pair for PAIR_S seconds. Returns the seconds."""
        self._pair_until = time.monotonic() + PAIR_S
        GLib.idle_add(lambda: self._apply_pairing() and False)
        return PAIR_S

    def _who(self, path):
        return "%s (%s)" % (self._names[path], _short(path)) if self._names.get(path) else _short(path) or "phone"

    # ---- D-Bus side (everything here runs on the GLib thread) ----------------------
    def start(self):
        threading.Thread(target=self._run, daemon=True).start()
        threading.Thread(target=self._send_loop, daemon=True).start()

    def _run(self):
        dbus.mainloop.glib.DBusGMainLoop(set_as_default=True)
        dbus.mainloop.glib.threads_init()
        said = False
        while True:                            # right after power-on the adapter may not be there yet
            try:
                self._bus = dbus.SystemBus()
                objects = dbus.Interface(self._bus.get_object(BLUEZ, "/"), OM).GetManagedObjects()
                adapter = next((p for p, i in sorted(objects.items()) if "org.bluez.GattManager1" in i and "org.bluez.LEAdvertisingManager1" in i), None)
                if adapter is not None:
                    break
                why = "no Bluetooth LE adapter"
            except Exception as e:
                why = str(e).split(";")[0]
            if not said:
                said = True
                self.log("BLE: waiting for Bluetooth (%s; bluetoothd running? user in group bluetooth?)" % why)
            self.status = "waiting"
            time.sleep(3)
        try:
            self._setup(adapter, objects)
        except Exception as e:
            self.status = "error"
            self.log("BLE: cannot start (%s)" % e)
            return
        GLib.MainLoop().run()

    def _setup(self, adapter, objects):
        bus = self._bus
        self._adapter = bus.get_object(BLUEZ, adapter)
        self._adapter_props = dbus.Interface(self._adapter, PROPS)
        self._adapter_props.Set(ADAPTER, "Powered", dbus.Boolean(True))
        self._adapter_props.Set(ADAPTER, "Alias", dbus.String(self.name))      # the name a paired phone lists
        self._adapter_props.Set(ADAPTER, "PairableTimeout", dbus.UInt32(0))
        for path, ifaces in objects.items():
            dev = ifaces.get(DEVICE)
            if dev is None or not str(path).startswith(str(adapter) + "/"):
                continue
            path = str(path)
            self._names[path] = str(dev.get("Alias") or dev.get("Name") or "")
            if dev.get("Paired"):
                self._trusted.add(path)        # (a pairing that was not kept is dropped by bluetoothd when the link below goes)
            # A phone still connected from before this start has a session with a process that is gone, and
            # the adapter cannot advertise while it holds that link: drop it, the phone connects again.
            if dev.get("Connected"):
                self.log("BLE: dropping a connection from before this start (%s)" % self._who(path))
                dbus.Interface(bus.get_object(BLUEZ, path), DEVICE).Disconnect(
                    reply_handler=lambda: None, error_handler=lambda e: None)
        self.log("BLE: paired devices: %s" % (", ".join(sorted(self._who(p) for p in self._trusted)) or "none"))

        try:                                       # pairing answers; without an agent bluetoothd refuses what the kernel asks
            self._agent = _Agent(bus, BASE + "/agent", lambda: bool(self._pairable))
            manager = dbus.Interface(bus.get_object(BLUEZ, "/org/bluez"), "org.bluez.AgentManager1")
            manager.RegisterAgent(dbus.ObjectPath(BASE + "/agent"), "NoInputNoOutput")
            manager.RequestDefaultAgent(dbus.ObjectPath(BASE + "/agent"))
        except Exception as e:
            self.log("BLE: no pairing agent (%s)" % str(e).split(";")[0])
        self._apply_pairing()
        GLib.timeout_add_seconds(5, self._apply_pairing)

        service_path = BASE + "/service0"
        chrc = lambda uuid, flags: {"Service": dbus.ObjectPath(service_path), "UUID": uuid.lower(), "Flags": dbus.Array(flags, signature="s")}
        self._rx = _Rx(bus, service_path + "/rx", chrc(RX_UUID, ["write", "write-without-response", "encrypt-write"]), self._written)
        self._tx = _Tx(bus, service_path + "/tx", chrc(TX_UUID, ["notify"]))
        self._info = _Info(bus, service_path + "/info", chrc(INFO_UUID, ["read"]),
                           lambda: b'{"pair":1,"open":%d}' % (1 if self._pairable else 0))
        service = _Service(bus, service_path, {"UUID": SERVICE_UUID.lower(), "Primary": dbus.Boolean(True),
                                               "Characteristics": dbus.Array([self._rx.path, self._tx.path, self._info.path], signature="o")})
        self._app = _Application(bus, [service, self._rx, self._tx, self._info])
        self._adv = _Advertisement(bus, BASE + "/adv0", {"Type": "peripheral", "LocalName": dbus.String(self.name),
                                                         "ServiceUUIDs": dbus.Array([SERVICE_UUID.lower()], signature="s")})
        bus.add_signal_receiver(self._device_changed, dbus_interface=PROPS, signal_name="PropertiesChanged",
                                arg0=DEVICE, path_keyword="path")
        bus.add_signal_receiver(self._device_added, dbus_interface=OM, signal_name="InterfacesAdded")
        bus.add_signal_receiver(self._device_removed, dbus_interface=OM, signal_name="InterfacesRemoved")
        dbus.Interface(self._adapter, "org.bluez.GattManager1").RegisterApplication(
            self._app, {}, reply_handler=self._registered, error_handler=lambda e: self._failed("registering the service", e))

    def _registered(self):
        self._adv_tries = 0
        self._advertise()

    def _advertise(self):
        dbus.Interface(self._adapter, "org.bluez.LEAdvertisingManager1").RegisterAdvertisement(
            self._adv, {}, reply_handler=self._advertising, error_handler=self._advertise_failed)
        return False                               # (GLib timeout: once)

    def _advertise_failed(self, error):            # e.g. the adapter is still busy with an old connection
        self._adv_tries += 1
        if self._adv_tries == 1:
            self._failed("advertising", "%s - trying again every 3 s" % error)
        GLib.timeout_add_seconds(3, self._advertise)

    def _advertising(self):
        self.status = "advertising"
        self.log("BLE: advertising as '%s' (service %s)" % (self.name, SERVICE_UUID))

    def _failed(self, what, error):
        self.status = "error"
        self.log("BLE: %s failed: %s" % (what, error))

    # ---- pairing -------------------------------------------------------------------
    def _pairing_reason(self):
        """Why a new device may pair right now, or None."""
        if not self._trusted:
            return "no device is paired yet"
        if time.monotonic() < self._pair_until:
            return "opened from a paired device"
        try:
            if 0 <= time.time() - os.path.getmtime(PAIR_FLAG) < PAIR_S:
                return "bridge.sh pair"
        except OSError:
            pass
        try:
            with open("/proc/uptime") as f:
                if float(f.read().split()[0]) < BOOT_PAIR_S:
                    return "just switched on"
        except (OSError, ValueError):
            pass
        return None

    def _apply_pairing(self):
        reason = self._pairing_reason()
        if (reason is not None) != self._pairable:
            self._pairable = reason is not None
            try:
                self._adapter_props.Set(ADAPTER, "Pairable", dbus.Boolean(self._pairable))
            except Exception as e:
                self.log("BLE: cannot switch pairing (%s)" % str(e).split(";")[0])
            self.log("BLE: pairing %s" % ("open - %s" % reason if self._pairable else "closed"))
        return True                                # (GLib timeout: keep going)

    def _track(self, path, props):
        """Device1 properties as they arrive: who is paired, who has gone."""
        if "Alias" in props or "Name" in props:
            self._names[path] = str(props.get("Alias") or props.get("Name"))
        if "Paired" in props:
            if not props["Paired"]:
                if path in self._trusted:
                    self._trusted.discard(path)
                    self.log("BLE: %s is no longer paired" % self._who(path))
            elif self._pairable:
                self._trusted.add(path)
                self._refused.discard(path)
                self.log("BLE: paired with %s" % self._who(path))
            else:                                  # e.g. a pairing without bonding, which the adapter still answers
                self.log("BLE: %s paired while pairing is closed - ignored and disconnected" % self._who(path))
                dbus.Interface(self._bus.get_object(BLUEZ, path), DEVICE).Disconnect(
                    reply_handler=lambda: None, error_handler=lambda e: None)
            self._apply_pairing()
        if "Connected" in props:
            if props["Connected"]:
                self._conn.add(path)
                self.log("BLE: %s connected%s" % (self._who(path), "" if path in self._trusted else " - not paired"))
                if path not in self._trusted:
                    GLib.timeout_add_seconds(UNPAIRED_OPEN_S if self._pairable else UNPAIRED_S, self._drop_unpaired, path)
            else:
                self._conn.discard(path)
                self.log("BLE: %s disconnected" % self._who(path))
                self._end_session(path)

    def _drop_unpaired(self, path):
        if path in self._conn and path not in self._trusted:
            self.log("BLE: %s did not pair - disconnected to keep the link free" % self._who(path))
            dbus.Interface(self._bus.get_object(BLUEZ, path), DEVICE).Disconnect(
                reply_handler=lambda: None, error_handler=lambda e: None)
        return False                               # (GLib timeout: once)

    def _device_added(self, path, interfaces):         # a phone BlueZ has not seen before arrives as a new object
        if DEVICE in interfaces:
            self._track(str(path), interfaces[DEVICE])

    def _device_changed(self, interface, changed, invalidated, path=None):
        self._track(str(path), changed)

    def _device_removed(self, path, interfaces):
        path = str(path)
        if DEVICE in interfaces:
            self._trusted.discard(path)
            self._conn.discard(path)
            self._names.pop(path, None)
            self._end_session(path)
            self._apply_pairing()

    # ---- the phone's session ---------------------------------------------------------
    def _written(self, data, options):
        cid = str(options.get("device", ""))
        if cid not in self._trusted:                  # bluetoothd only lets encrypted writes through; this is the bridge's own list
            if cid not in self._refused:
                self._refused.add(cid)
                self.log("BLE: ignoring %s - not paired with this bridge" % self._who(cid))
            return
        if "mtu" in options:
            self.set_mtu(cid, options["mtu"])
        try:
            if self._session != cid:
                if self._session is not None:
                    self._end_session(self._session)
                self._session, self._since = cid, time.time()
                self.log("BLE: %s is on" % self._who(cid))
                self.on_subscribe(cid)
            self.on_chunk(cid, data)
        except Exception as e:                        # never let a Python error go back to bluetoothd as a failed write
            self.log("BLE callback error: %s: %s" % (type(e).__name__, e))

    def _end_session(self, path):
        self.mtu.pop(path, None)
        if self._session == path:
            self._session = None
            self.on_unsubscribe(path)

    # ---- sending (own thread; D-Bus calls are handed to the GLib thread) -----------
    def send(self, message, key=None):
        """Queue message bytes (from ble.pack()). A later message with the same key replaces an unsent earlier one."""
        with self._cv:
            self._out[key if key is not None else object()] = message
            self._cv.notify()

    def _send_loop(self):
        while True:
            with self._cv:
                while not self._out:
                    self._cv.wait()
                _, message = self._out.popitem(last=False)
            session = self._session
            if session is None:
                continue
            size = self.mtu.get(session, DEFAULT_MTU) - 3
            for chunk in self._chunker.split(message, max(20, min(size, 512))):
                GLib.idle_add(self._emit, chunk)
            time.sleep(len(message) / float(PACE_BYTES_PER_S))

    def _emit(self, chunk):
        if self._session is not None:
            self._tx.notify(chunk)
        return False
