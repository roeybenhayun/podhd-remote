package org.podhd500.remote;

import android.Manifest;
import android.app.Activity;
import android.bluetooth.BluetoothAdapter;
import android.content.Intent;
import android.content.pm.PackageManager;
import android.os.Build;
import android.os.Bundle;
import android.view.WindowManager;
import android.webkit.JavascriptInterface;
import android.webkit.WebView;
import android.webkit.WebViewClient;

import org.json.JSONObject;

import java.io.ByteArrayOutputStream;
import java.io.InputStream;
import java.nio.charset.StandardCharsets;

/**
 * Shell around the shared web UI (assets/www, the same files as ui).
 * The page talks to window.PodBridge; this class carries those messages over BleLink
 * and hands everything coming back to window.podOnMessage(json).
 */
public class MainActivity extends Activity implements BleLink.Listener {
    private static final int REQUEST_BLUETOOTH = 1;
    private WebView web;
    private BleLink link;

    @Override
    protected void onCreate(Bundle state) {
        super.onCreate(state);
        getWindow().addFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON);
        link = new BleLink(this, this);
        web = new WebView(this);
        web.setBackgroundColor(0xFF0B0C0E);
        web.getSettings().setJavaScriptEnabled(true);
        web.getSettings().setDomStorageEnabled(true);        // localStorage: the last state, shown while not connected
        web.setWebViewClient(new WebViewClient());
        web.addJavascriptInterface(new Bridge(), "PodBridge");
        setContentView(web);
        web.loadUrl("file:///android_asset/www/index.html");
    }

    @Override
    protected void onDestroy() {
        link.stop();
        web.destroy();
        super.onDestroy();
    }

    /** What the page sees as window.PodBridge. Called on a WebView thread. */
    private final class Bridge {
        @JavascriptInterface
        public void start() {
            runOnUiThread(MainActivity.this::startLink);
        }

        @JavascriptInterface
        public void send(String json) {
            link.send(json);
        }

        /** This app's version, for the Setup page. */
        @JavascriptInterface
        public String version() {
            try {
                return getPackageManager().getPackageInfo(getPackageName(), 0).versionName;
            } catch (Exception e) {
                return "";
            }
        }

        /** Pair this phone with the bridge that was found (Android asks the user to confirm). */
        @JavascriptInterface
        public void pair() {
            link.pair();
        }

        /** "tablet" or "phone", by Android's own rule (shorter side of the screen 600 dp or more); picks the page layout. */
        @JavascriptInterface
        public String formFactor() {
            return getResources().getConfiguration().smallestScreenWidthDp >= 600 ? "tablet" : "phone";
        }

        /** Let go of the bridge so that another device can use it; connect() takes it up again. */
        @JavascriptInterface
        public void disconnect() {
            link.release();
        }

        @JavascriptInterface
        public void connect() {
            link.resume();
        }

        /** Ask the user to switch Bluetooth on. */
        @JavascriptInterface
        public void enableBluetooth() {
            runOnUiThread(() -> {
                try {
                    startActivity(new Intent(BluetoothAdapter.ACTION_REQUEST_ENABLE));
                } catch (RuntimeException e) {                  // permission not granted yet, or no such screen
                    startLink();
                }
            });
        }

        @JavascriptInterface
        public String asset(String name) {
            if (name == null || name.contains("/") || name.contains("..")) return "";
            try (InputStream in = getAssets().open("www/" + name)) {
                ByteArrayOutputStream out = new ByteArrayOutputStream();
                byte[] block = new byte[16384];
                for (int n; (n = in.read(block)) > 0; ) out.write(block, 0, n);
                return new String(out.toByteArray(), StandardCharsets.UTF_8);
            } catch (Exception e) {
                return "";
            }
        }
    }

    private String[] neededPermissions() {
        return Build.VERSION.SDK_INT >= 31
                ? new String[]{Manifest.permission.BLUETOOTH_SCAN, Manifest.permission.BLUETOOTH_CONNECT}
                : new String[]{Manifest.permission.ACCESS_FINE_LOCATION};
    }

    private void startLink() {
        for (String p : neededPermissions()) {
            if (checkSelfPermission(p) != PackageManager.PERMISSION_GRANTED) {
                requestPermissions(neededPermissions(), REQUEST_BLUETOOTH);
                return;
            }
        }
        link.start();
    }

    @Override
    public void onRequestPermissionsResult(int request, String[] permissions, int[] results) {
        if (request != REQUEST_BLUETOOTH) return;
        boolean granted = results.length > 0;
        for (int r : results) granted &= r == PackageManager.PERMISSION_GRANTED;
        if (granted) link.start();
        else onLink("denied");
    }

    // ---- BleLink.Listener (main thread) -------------------------------------------
    @Override
    public void onLink(String state) {
        toPage("{\"t\":\"link\",\"state\":\"" + state + "\"}");
    }

    @Override
    public void onMessage(String json) {
        toPage(json);
    }

    private void toPage(String json) {
        web.post(() -> web.evaluateJavascript("window.podOnMessage&&window.podOnMessage(" + JSONObject.quote(json) + ")", null));
    }
}
