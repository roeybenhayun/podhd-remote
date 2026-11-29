package org.podhd500.remote;

import android.bluetooth.BluetoothAdapter;
import android.bluetooth.BluetoothDevice;
import android.bluetooth.BluetoothGatt;
import android.bluetooth.BluetoothGattCallback;
import android.bluetooth.BluetoothGattCharacteristic;
import android.bluetooth.BluetoothGattDescriptor;
import android.bluetooth.BluetoothGattService;
import android.bluetooth.BluetoothManager;
import android.bluetooth.BluetoothProfile;
import android.bluetooth.BluetoothStatusCodes;
import android.bluetooth.le.BluetoothLeScanner;
import android.bluetooth.le.ScanCallback;
import android.bluetooth.le.ScanRecord;
import android.bluetooth.le.ScanResult;
import android.bluetooth.le.ScanSettings;
import android.content.BroadcastReceiver;
import android.content.Context;
import android.content.Intent;
import android.content.IntentFilter;
import android.os.Build;
import android.os.Handler;
import android.os.Looper;
import android.os.ParcelUuid;

import java.nio.charset.StandardCharsets;
import java.util.ArrayDeque;
import java.util.List;
import java.util.UUID;

/**
 * Bluetooth LE central for the bridge link (docs/link-protocol.md).
 * Finds the bridge by its service UUID, connects, subscribes to TX, and then moves JSON
 * text in both directions. Reconnects by itself. Everything runs on the main thread.
 * The caller must hold the Bluetooth runtime permissions before start().
 *
 * Pairing: a bridge that has the INFO characteristic only listens to a paired phone. When this
 * phone is not paired with it, the link stops at "unpaired" (or "locked": the bridge is not
 * taking new devices right now) and waits for pair() - the app's Pair button - which starts
 * Android's own pairing. Once paired, every later connection is encrypted without asking.
 */
@SuppressWarnings({"deprecation", "MissingPermission"})
final class BleLink {
    interface Listener {
        /** scanning, connecting, connected, disconnected, off, unpaired, locked, pairing */
        void onLink(String state);

        void onMessage(String json);
    }

    static final UUID SERVICE = UUID.fromString("7A1E0001-5F2B-4C1D-9A3E-50D0D500B1E0");
    static final UUID RX = UUID.fromString("7A1E0002-5F2B-4C1D-9A3E-50D0D500B1E0");
    static final UUID TX = UUID.fromString("7A1E0003-5F2B-4C1D-9A3E-50D0D500B1E0");
    static final UUID CCCD = UUID.fromString("00002902-0000-1000-8000-00805f9b34fb");
    static final UUID INFO = UUID.fromString("7A1E0004-5F2B-4C1D-9A3E-50D0D500B1E0");
    static final String NAME = "PODHD Link";
    private static final int MAX_QUEUE = 400;

    private final Context context;
    private final Listener listener;
    private final Handler main = new Handler(Looper.getMainLooper());
    private final ArrayDeque<byte[]> queue = new ArrayDeque<>();
    private BluetoothAdapter adapter;
    private BluetoothLeScanner scanner;
    private BluetoothGatt gatt;
    private BluetoothGattCharacteristic rx;
    private Framing.Chunker chunker = new Framing.Chunker();
    private Framing.Reassembler reassembler = new Framing.Reassembler();
    private int chunkSize = 20, seenGaps, session;
    private boolean running, scanning, writing;
    private boolean discovering, subscribing;        // once per connection: Android may deliver onMtuChanged / onServicesDiscovered twice
    private BluetoothDevice lastDevice;              // the bridge, once found
    private boolean pairRequested;                   // the user asked to pair
    private int pairTries;                           // connection attempts left for that request
    private boolean bonding;                         // Android's pairing is running
    private boolean parked;                          // not paired, or let go by the user: nothing happens until pair() / resume()
    private boolean awaitingLink;                    // the first write of a connection is out; "connected" once it is confirmed
    private boolean receiving;
    private long lastScanStart;
    private int scanRun;
    private static final long SCAN_GAP_MS = 7000;    // Android silently starves an app that starts more than 5 scans in 30 s
    private static final long SCAN_WATCHDOG_MS = 25000;

    BleLink(Context context, Listener listener) {
        this.context = context.getApplicationContext();
        this.listener = listener;
    }

    void start() {
        main.post(() -> {
            if (running) return;
            running = true;
            if (!receiving) {
                IntentFilter filter = new IntentFilter(BluetoothDevice.ACTION_BOND_STATE_CHANGED);
                // "exported": the sender is the Bluetooth stack, another app as far as Android is concerned (seen: with
                // RECEIVER_NOT_EXPORTED nothing arrives). The action is protected, so no other app can send it.
                if (Build.VERSION.SDK_INT >= 33) context.registerReceiver(bondReceiver, filter, Context.RECEIVER_EXPORTED);
                else context.registerReceiver(bondReceiver, filter);
                receiving = true;
            }
            scan();
        });
    }

    /** The user wants this phone paired with the bridge that was found. */
    void pair() {
        main.post(() -> {
            if (!running || bonding) return;
            pairRequested = true;
            pairTries = 3;
            if (gatt != null) return;                 // a connection is on its way: it will pair when it gets there
            parked = false;
            if (lastDevice != null) connect(lastDevice);
            else scan();
        });
    }

    /** The user lets go of the bridge (it takes one device at a time): no searching until resume(). */
    void release() {
        main.post(() -> {
            if (!running) return;
            stopScan();
            park("released");
        });
    }

    /** Undo release(): look for the bridge again. */
    void resume() {
        main.post(() -> {
            if (!running || gatt != null || bonding) return;
            parked = false;
            listener.onLink("scanning");
            scan();
        });
    }

    void stop() {
        main.post(() -> {
            running = false;
            stopScan();
            closeGatt();
            if (receiving) {
                receiving = false;
                try {
                    context.unregisterReceiver(bondReceiver);
                } catch (RuntimeException ignored) {
                }
            }
        });
    }

    /** Queue one JSON message for the bridge. Dropped when not connected. */
    void send(String json) {
        main.post(() -> {
            if (rx == null) return;
            if (queue.size() > MAX_QUEUE) queue.clear();          // link stalled: do not pile up stale slider moves
            queue.addAll(chunker.split(Framing.pack(json), chunkSize));
            pump();
        });
    }

    // ---- scanning ------------------------------------------------------------------
    private void scan() {
        if (!running || gatt != null || scanning || parked) return;
        long wait = lastScanStart + SCAN_GAP_MS - android.os.SystemClock.elapsedRealtime();
        if (lastScanStart != 0 && wait > 0) {
            main.postDelayed(this::scan, wait);
            return;
        }
        BluetoothManager manager = (BluetoothManager) context.getSystemService(Context.BLUETOOTH_SERVICE);
        adapter = manager == null ? null : manager.getAdapter();
        scanner = adapter != null && adapter.isEnabled() ? adapter.getBluetoothLeScanner() : null;
        if (scanner == null) {
            listener.onLink("off");
            main.postDelayed(this::scan, 2000);
            return;
        }
        BluetoothDevice held = heldBySystem(manager);
        if (held != null) {                                        // already linked: it is not advertising, a scan would find nothing
            connect(held);
            return;
        }
        try {
            ScanSettings settings = new ScanSettings.Builder().setScanMode(ScanSettings.SCAN_MODE_LOW_LATENCY).build();
            scanner.startScan(null, settings, scanCallback);
            scanning = true;
            lastScanStart = android.os.SystemClock.elapsedRealtime();
            final int run = ++scanRun;
            listener.onLink("scanning");
            main.postDelayed(() -> {                               // nothing found: the scan may have been starved - start a fresh one
                if (scanning && run == scanRun) {
                    stopScan();
                    scan();
                }
            }, SCAN_WATCHDOG_MS);
        } catch (RuntimeException e) {                             // permission revoked, adapter switching off, ...
            listener.onLink("off");
            main.postDelayed(this::scan, 2000);
        }
    }

    /** The paired bridge, if the phone still has a Bluetooth link to it although this app has none (e.g. the app was killed). */
    private BluetoothDevice heldBySystem(BluetoothManager manager) {
        try {
            for (BluetoothDevice d : manager.getConnectedDevices(BluetoothProfile.GATT)) {
                if (d.getBondState() == BluetoothDevice.BOND_BONDED && (d.equals(lastDevice) || NAME.equals(d.getName()))) return d;
            }
        } catch (RuntimeException ignored) {
        }
        return null;
    }

    private void stopScan() {
        if (!scanning) return;
        scanning = false;
        try {
            scanner.stopScan(scanCallback);
        } catch (RuntimeException ignored) {
        }
    }

    private final ScanCallback scanCallback = new ScanCallback() {
        @Override
        public void onScanResult(int callbackType, ScanResult result) {
            ScanRecord record = result.getScanRecord();
            if (record == null) return;
            List<ParcelUuid> uuids = record.getServiceUuids();
            boolean match = uuids != null && uuids.contains(new ParcelUuid(SERVICE));
            if (!match && !NAME.equals(record.getDeviceName())) return;
            BluetoothDevice device = result.getDevice();
            main.post(() -> connect(device));
        }

        @Override
        public void onScanFailed(int errorCode) {
            main.post(() -> {
                scanning = false;
                listener.onLink("disconnected");
                main.postDelayed(BleLink.this::scan, SCAN_GAP_MS);
            });
        }
    };

    // ---- connection ----------------------------------------------------------------
    private void connect(BluetoothDevice device) {
        if (!running || gatt != null) return;
        stopScan();
        listener.onLink(pairRequested ? "pairing" : "connecting");
        final int mine = ++session;
        discovering = false;
        subscribing = false;
        lastDevice = device;
        gatt = device.connectGatt(context, false, gattCallback, BluetoothDevice.TRANSPORT_LE);
        main.postDelayed(() -> {                                   // never reached "connected": start over
            if (mine == session && (rx == null || awaitingLink) && gatt != null && !bonding) retry();
        }, 12000);
        main.postDelayed(() -> {                                   // the pairing question was left unanswered
            if (mine == session && bonding && gatt != null) pairingEnded(false);
        }, 60000);
    }

    private void closeGatt() {
        rx = null;
        writing = false;
        bonding = false;
        awaitingLink = false;
        queue.clear();
        session++;
        if (gatt != null) {
            try {
                gatt.disconnect();
                gatt.close();
            } catch (RuntimeException ignored) {
            }
            gatt = null;
        }
    }

    private void retry() {
        closeGatt();
        if (pairRequested && --pairTries <= 0) pairRequested = false;   // do not keep bringing up the pairing question
        if (!running) return;
        listener.onLink("disconnected");
        main.postDelayed(this::scan, 1500);
    }

    private void discover(BluetoothGatt g) {
        if (discovering) return;
        discovering = true;
        try {                                           // Android keeps a paired device's services from last time; the bridge's may have changed
            BluetoothGatt.class.getMethod("refresh").invoke(g);
        } catch (Throwable ignored) {
        }
        g.discoverServices();
    }

    /** Found, but this phone is not paired with it: let go of the connection and wait for pair(). */
    private void park(String state) {
        closeGatt();
        parked = true;
        pairRequested = false;
        listener.onLink(state);
    }

    private void gotInfo(BluetoothGatt g, byte[] value) {
        main.post(() -> {
            if (g != gatt || rx != null || bonding) return;
            String text = value == null ? "" : new String(value, StandardCharsets.UTF_8);
            boolean open = !text.contains("\"open\":0");
            if (!pairRequested) {
                park(open ? "unpaired" : "locked");
            } else if (!open) {
                park("locked");
            } else {
                bonding = true;
                listener.onLink("pairing");
                boolean started;
                try {
                    started = g.getDevice().createBond();
                } catch (RuntimeException e) {
                    started = false;
                }
                if (!started) pairingEnded(false);
                else watchBond(g, session, false);
            }
        });
    }

    /** Looks at the bond state itself, in case the broadcast about it does not arrive. */
    private void watchBond(BluetoothGatt g, int mine, boolean seenBonding) {
        main.postDelayed(() -> {
            if (mine != session || g != gatt || !bonding) return;
            int state = g.getDevice().getBondState();
            if (state == BluetoothDevice.BOND_BONDED) pairingEnded(true);
            else if (state == BluetoothDevice.BOND_NONE && seenBonding) pairingEnded(false);
            else watchBond(g, mine, seenBonding || state == BluetoothDevice.BOND_BONDING);
        }, 500);
    }

    private void pairingEnded(boolean paired) {
        bonding = false;
        pairRequested = false;
        final BluetoothGatt g = gatt;
        if (!paired || g == null) {
            park("unpaired");
            return;
        }
        final int mine = session;
        main.postDelayed(() -> {                        // give Android a moment to finish its own business with the new bond
            if (mine == session && g == gatt) subscribe(g);
        }, 600);
    }

    private final BroadcastReceiver bondReceiver = new BroadcastReceiver() {
        @Override
        public void onReceive(Context c, Intent intent) {
            BluetoothDevice device = intent.getParcelableExtra(BluetoothDevice.EXTRA_DEVICE);
            int state = intent.getIntExtra(BluetoothDevice.EXTRA_BOND_STATE, BluetoothDevice.ERROR);
            main.post(() -> {
                if (gatt == null || device == null || !device.equals(gatt.getDevice())) return;
                if (bonding) {
                    if (state == BluetoothDevice.BOND_BONDED) pairingEnded(true);
                    else if (state == BluetoothDevice.BOND_NONE) pairingEnded(false);
                } else if (state == BluetoothDevice.BOND_NONE && rx != null) {
                    retry();                            // the pairing was removed in the phone's settings while connected
                }
            });
        }
    };

    private void subscribe(BluetoothGatt g) {
        BluetoothGattService service = g.getService(SERVICE);
        BluetoothGattCharacteristic tx = service == null ? null : service.getCharacteristic(TX);
        BluetoothGattDescriptor cccd = tx == null ? null : tx.getDescriptor(CCCD);
        if (cccd == null || !g.setCharacteristicNotification(tx, true)) {
            retry();
            return;
        }
        boolean ok;
        if (Build.VERSION.SDK_INT >= 33) {
            ok = g.writeDescriptor(cccd, BluetoothGattDescriptor.ENABLE_NOTIFICATION_VALUE) == BluetoothStatusCodes.SUCCESS;
        } else {
            cccd.setValue(BluetoothGattDescriptor.ENABLE_NOTIFICATION_VALUE);
            ok = g.writeDescriptor(cccd);
        }
        if (!ok) retry();
    }

    private final BluetoothGattCallback gattCallback = new BluetoothGattCallback() {
        @Override
        public void onConnectionStateChange(BluetoothGatt g, int status, int newState) {
            main.post(() -> {
                if (g != gatt) return;
                if (status != BluetoothGatt.GATT_SUCCESS || newState != BluetoothProfile.STATE_CONNECTED) {
                    retry();
                    return;
                }
                g.requestConnectionPriority(BluetoothGatt.CONNECTION_PRIORITY_HIGH);
                if (!g.requestMtu(517)) discover(g);
            });
        }

        @Override
        public void onMtuChanged(BluetoothGatt g, int mtu, int status) {
            main.post(() -> {
                if (g != gatt) return;
                if (status == BluetoothGatt.GATT_SUCCESS) chunkSize = Math.max(20, Math.min(mtu - 3, 512));
                discover(g);
            });
        }

        @Override
        public void onServicesDiscovered(BluetoothGatt g, int status) {
            main.post(() -> {
                if (g != gatt || subscribing) return;              // a second callback must not write the descriptor again (it would fail as busy)
                subscribing = true;
                BluetoothGattService service = status == BluetoothGatt.GATT_SUCCESS ? g.getService(SERVICE) : null;
                BluetoothGattCharacteristic tx = service == null ? null : service.getCharacteristic(TX);
                BluetoothGattCharacteristic write = service == null ? null : service.getCharacteristic(RX);
                if (write == null || tx == null) {
                    retry();
                    return;
                }
                BluetoothGattCharacteristic info = service.getCharacteristic(INFO);
                if (info != null && g.getDevice().getBondState() != BluetoothDevice.BOND_BONDED) {
                    if (!g.readCharacteristic(info)) gotInfo(g, null);     // this bridge wants the phone paired first
                    return;
                }
                pairRequested = false;
                subscribe(g);
            });
        }

        @Override
        public void onCharacteristicRead(BluetoothGatt g, BluetoothGattCharacteristic c, byte[] value, int status) {   // Android 13+
            if (INFO.equals(c.getUuid())) gotInfo(g, status == BluetoothGatt.GATT_SUCCESS ? value : null);
        }

        @Override
        public void onCharacteristicRead(BluetoothGatt g, BluetoothGattCharacteristic c, int status) {                 // Android 8-12
            byte[] value = c.getValue();
            if (INFO.equals(c.getUuid())) gotInfo(g, status == BluetoothGatt.GATT_SUCCESS && value != null ? value.clone() : null);
        }

        @Override
        public void onDescriptorWrite(BluetoothGatt g, BluetoothGattDescriptor descriptor, int status) {
            main.post(() -> {
                if (g != gatt) return;
                if (status != BluetoothGatt.GATT_SUCCESS) {
                    retry();
                    return;
                }
                chunker = new Framing.Chunker();
                reassembler = new Framing.Reassembler();
                seenGaps = 0;
                queue.clear();
                writing = false;
                rx = g.getService(SERVICE).getCharacteristic(RX);
                // First write of the connection, and the only one sent with a reply: a bridge that wants an
                // encrypted link refuses it until the link is encrypted, and Android then encrypts and repeats it.
                // "connected" follows when it has gone through. (A BlueZ bridge also needs the MTU from it.)
                awaitingLink = true;
                send("{\"op\":\"link\",\"mtu\":" + (chunkSize + 3) + "}");
            });
        }

        @Override
        public void onCharacteristicChanged(BluetoothGatt g, BluetoothGattCharacteristic c, byte[] value) {   // Android 13+
            received(g, value);
        }

        @Override
        public void onCharacteristicChanged(BluetoothGatt g, BluetoothGattCharacteristic c) {                 // Android 8-12
            byte[] value = c.getValue();
            received(g, value == null ? null : value.clone());
        }

        @Override
        public void onCharacteristicWrite(BluetoothGatt g, BluetoothGattCharacteristic c, int status) {
            main.post(() -> {
                if (g != gatt) return;
                writing = false;
                if (awaitingLink) {
                    if (status != BluetoothGatt.GATT_SUCCESS) {
                        retry();
                        return;
                    }
                    awaitingLink = false;
                    listener.onLink("connected");
                }
                pump();
            });
        }
    };

    private void received(BluetoothGatt g, byte[] value) {
        main.post(() -> {
            if (g != gatt) return;
            String json = reassembler.feed(value);
            if (reassembler.gaps != seenGaps) {                     // something was lost: ask for a fresh snapshot
                seenGaps = reassembler.gaps;
                send("{\"op\":\"sync\"}");
            }
            if (json != null) listener.onMessage(json);
        });
    }

    // ---- writing: one chunk in flight at a time --------------------------------------
    private void pump() {
        if (writing || rx == null || gatt == null || queue.isEmpty()) return;
        byte[] chunk = queue.poll();
        final boolean first = awaitingLink;
        int type = first ? BluetoothGattCharacteristic.WRITE_TYPE_DEFAULT : BluetoothGattCharacteristic.WRITE_TYPE_NO_RESPONSE;
        boolean ok;
        try {
            if (Build.VERSION.SDK_INT >= 33) {
                ok = gatt.writeCharacteristic(rx, chunk, type) == BluetoothStatusCodes.SUCCESS;
            } else {
                rx.setWriteType(type);
                rx.setValue(chunk);
                ok = gatt.writeCharacteristic(rx);
            }
        } catch (RuntimeException e) {
            ok = false;
        }
        if (ok) {
            writing = true;
            final int mine = session;
            main.postDelayed(() -> {                               // the write callback never came: carry on
                if (mine != session || !writing) return;
                if (first && awaitingLink) {                       // ... except for the first one: the bridge is not listening
                    retry();
                    return;
                }
                writing = false;
                pump();
            }, first ? 8000 : 1000);
        } else {
            queue.addFirst(chunk);
            main.postDelayed(this::pump, 30);
        }
    }
}
