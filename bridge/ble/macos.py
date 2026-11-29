"""macOS backend of the bridge's Bluetooth LE link (CoreBluetooth through pyobjc).

Same GATT service as the Linux backend (bluez.py). No pairing here: this is the development bridge.
Link specification: docs/link-protocol.md. Framing and the bridge itself: link.py.
"""
import collections
import threading

from bridge.ble.link import SERVICE_UUID, RX_UUID, TX_UUID, DEVICE_NAME, Chunker


class Peripheral:
    """GATT server with one service: RX (write) and TX (notify). macOS only (pyobjc)."""

    def __init__(self, on_chunk, on_subscribe, on_unsubscribe, name=DEVICE_NAME, log=print):
        self.on_chunk, self.on_subscribe, self.on_unsubscribe, self.name, self.log = on_chunk, on_subscribe, on_unsubscribe, name, log
        self.centrals = {}                     # id -> CBCentral, subscribed to TX
        self.status = "starting"
        self._out = collections.OrderedDict()
        self._cv = threading.Condition()
        self._ready = threading.Event()
        self._chunker = Chunker()

    @property
    def connected(self):
        return bool(self.centrals)

    def set_mtu(self, cid, mtu):               # CoreBluetooth knows each central's packet size itself
        pass

    def open_pairing(self):                    # no pairing on this backend (development bridge)
        return 0

    def start(self):
        import objc
        import CoreBluetooth as CB
        import dispatch
        from Foundation import NSObject, NSData
        self._CB, self._NSData = CB, NSData
        outer = self

        def guarded(fn):
            def wrapper(*a):
                try:
                    return fn(*a)
                except Exception as e:                       # never let a Python error cross into CoreBluetooth
                    outer.log("BLE callback error: %s: %s" % (type(e).__name__, e))
            return wrapper

        class PodHDBleDelegate(NSObject, protocols=[objc.protocolNamed("CBPeripheralManagerDelegate")]):
            @guarded
            def peripheralManagerDidUpdateState_(self, mgr):
                outer._on_state(mgr.state())

            @guarded
            def peripheralManager_didAddService_error_(self, mgr, service, error):
                if error is not None:
                    outer.status = "error"
                    return outer.log("BLE: adding the service failed: %s" % error)
                mgr.startAdvertising_({CB.CBAdvertisementDataLocalNameKey: outer.name,
                                       CB.CBAdvertisementDataServiceUUIDsKey: [CB.CBUUID.UUIDWithString_(SERVICE_UUID)]})

            @guarded
            def peripheralManagerDidStartAdvertising_error_(self, mgr, error):
                outer.status = "error" if error is not None else "advertising"
                outer.log("BLE: advertising failed: %s" % error if error is not None else
                          "BLE: advertising as '%s' (service %s)" % (outer.name, SERVICE_UUID))

            @guarded
            def peripheralManager_central_didSubscribeToCharacteristic_(self, mgr, central, ch):
                cid = str(central.identifier().UUIDString())
                outer.centrals[cid] = central
                outer.log("BLE: phone connected (%s, %d bytes per packet)" % (cid[:8], central.maximumUpdateValueLength()))
                outer.on_subscribe(cid)

            @guarded
            def peripheralManager_central_didUnsubscribeFromCharacteristic_(self, mgr, central, ch):
                cid = str(central.identifier().UUIDString())
                outer.centrals.pop(cid, None)
                outer.log("BLE: phone disconnected (%s)" % cid[:8])
                outer.on_unsubscribe(cid)

            @guarded
            def peripheralManager_didReceiveWriteRequests_(self, mgr, requests):
                for r in requests:
                    value = r.value()
                    outer.on_chunk(str(r.central().identifier().UUIDString()), bytes(value) if value is not None else b"")
                mgr.respondToRequest_withResult_(requests[0], CB.CBATTErrorSuccess)

            @guarded
            def peripheralManagerIsReadyToUpdateSubscribers_(self, mgr):
                outer._ready.set()

        self._delegate = PodHDBleDelegate.alloc().init()
        self._queue = dispatch.dispatch_queue_create(b"podhd500.ble", None)
        self._mgr = CB.CBPeripheralManager.alloc().initWithDelegate_queue_options_(self._delegate, self._queue, None)
        threading.Thread(target=self._send_loop, daemon=True).start()

    def _on_state(self, state):
        CB = self._CB
        names = {CB.CBManagerStatePoweredOn: "on", CB.CBManagerStatePoweredOff: "Bluetooth is switched off",
                 CB.CBManagerStateUnauthorized: "not allowed to use Bluetooth (System Settings > Privacy & Security > Bluetooth)",
                 CB.CBManagerStateUnsupported: "this Mac has no Bluetooth LE"}
        if state != CB.CBManagerStatePoweredOn:
            self.status = names.get(state, "state %d" % state)
            return self.log("BLE: %s" % self.status)
        props_rx = CB.CBCharacteristicPropertyWrite | CB.CBCharacteristicPropertyWriteWithoutResponse
        self._rx = CB.CBMutableCharacteristic.alloc().initWithType_properties_value_permissions_(
            CB.CBUUID.UUIDWithString_(RX_UUID), props_rx, None, CB.CBAttributePermissionsWriteable)
        self._tx = CB.CBMutableCharacteristic.alloc().initWithType_properties_value_permissions_(
            CB.CBUUID.UUIDWithString_(TX_UUID), CB.CBCharacteristicPropertyNotify, None, CB.CBAttributePermissionsReadable)
        service = CB.CBMutableService.alloc().initWithType_primary_(CB.CBUUID.UUIDWithString_(SERVICE_UUID), True)
        service.setCharacteristics_([self._rx, self._tx])
        self._mgr.removeAllServices()
        self._mgr.addService_(service)

    def send(self, message, key=None):
        """Queue message bytes (from pack()). A later message with the same key replaces an unsent earlier one."""
        with self._cv:
            self._out[key if key is not None else object()] = message
            self._cv.notify()

    def _send_loop(self):
        while True:
            with self._cv:
                while not self._out:
                    self._cv.wait()
                _, message = self._out.popitem(last=False)
            centrals = list(self.centrals.values())
            if not centrals:
                continue
            size = max(20, min([c.maximumUpdateValueLength() for c in centrals] + [512]))
            for chunk in self._chunker.split(message, size):
                if not self._push(chunk):
                    break

    def _push(self, chunk):
        data = self._NSData.dataWithBytes_length_(chunk, len(chunk))
        for _ in range(40):
            self._ready.clear()
            if self._mgr.updateValue_forCharacteristic_onSubscribedCentrals_(data, self._tx, None):
                return True
            if not self.centrals:
                return False
            self._ready.wait(0.5)                      # transmit queue full: wait for "ready to update subscribers"
        return False
