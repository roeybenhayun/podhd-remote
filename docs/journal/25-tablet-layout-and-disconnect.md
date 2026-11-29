# 25 — Tablet layout, and a Disconnect button

Date: 2026-11-21. Asked for: install the app on an Android tablet, a UI that
fits a tablet (chosen by the device's form factor), and a button in the app
to disconnect from the link.

## Form factor

- The app shell tells the page: `PodBridge.formFactor()` = `tablet` when
  Android's `smallestScreenWidthDp` is 600 or more, else `phone` (Android's
  own rule for tablets).
- In a browser the page measures the screen the same way
  (`min(screen.width, screen.height) >= 600`).
- Either way the window must be 600 px wide, so a tablet's narrow split-screen
  gets the phone layout. The window's height is not used: the on-screen
  keyboard must not turn a tablet into a phone.
- Result goes to `html[data-form]`; the tablet rules are one block at the end
  of `style.css`. Nothing above it changed, so the phone looks as before
  (checked with a phone-size render).

Tried first: only `screen.width/height`. Dropped as the only source because I
could not confirm on a device what the WebView reports there, and Android has
the answer anyway.

## What a tablet gets

- Larger header, tabs, signal chain, gear and preset buttons.
- Upright: amp photo and panel on top, cab next to the power amp below — the
  whole amp page fits without scrolling at 800 × 1280 (before: scrolled).
- On its side: the tabs are a rail on the left (the bottom bar costs height
  there); amp on the left, cab and power amp on the right. Gear size follows
  the window's height. Fits without scrolling at 1280 × 800 and 1340 × 740;
  at 1000 × 600 and 600 × 960 the amp page still scrolls about 100 px.
- The first attempt at the upright amp grid (`max-content` column for the cab)
  collapsed the power amp into a 150 px column: the amp spans both columns
  and its width went to the `max-content` one. Fixed column widths instead.

Only rendered in headless Chrome so far. **No tablet was on USB while this was
written**, so nothing here has been seen on a real tablet.

`tools/appshots.sh` has tablet shots now. The screenshots in `docs/ui/new/`
were not regenerated; the desktop ones there now differ (a wide browser
window gets the tablet layout with the rail).

## Disconnect / Connect

The bridge talks to one device at a time and does not advertise while it has
one (journal 18). So a second device (the tablet) can only reach it when the
first lets go — closing the app was the only way so far, and "Pair another
device" (journal 21) could not have worked without that.

- Setup → Bluetooth: state line, **Disconnect** (or **Connect**), "Pair
  another device". After opening pairing the card says to disconnect here and
  pair on the other device.
- `BleLink.release()`: closes the link and parks (no scanning) with link state
  `released`; `resume()` searches again. The note under the header shows
  "Disconnected from PODHD Link · another device can use it now" with a
  Connect button.
- It lasts until Connect is tapped or the app is closed and started again
  (not stored).
- Nothing new on the bridge: it sees the device go and advertises again.

## Checks

- `tools/apptest.sh`: 80 / 90 / 16 pass (new: Disconnect, stays disconnected,
  Connect, pairing hint, tablet ↔ phone switch when the window is narrowed).
- Pixel 6, app 0.2.16, real bridge: Disconnect → status "Disconnected", still
  so 15 s later, bridge log "disconnected", no LE link on the Jetson;
  Connect → "Connected" within 9 s, bridge log "connected / is on".
- Not tested at that point: a second device taking over the bridge after
  Disconnect; the tablet itself. Both done below.

## On the tablet (same day)

Samsung Galaxy Tab S4 (SM-T830), Android 10, 1600 × 2560 at 360 dpi =
711 × 1138 dp; WebView 157.

- adb did not list it until "USB debugging" itself was switched on inside
  Developer options (the Mac only saw MTP and a modem interface before).
- Android 10 asks for the location permission before the app may search for
  Bluetooth LE devices (the manifest already had it for Android 8–11).
- Second device: on the phone "Pair another device" then Disconnect; on the
  tablet Pair. Done by the user; the tablet came up "Connected" with the
  POD's current preset. First time two devices are paired with the bridge.
- App 0.2.16, upright: tablet layout, amp page fits.
- App 0.2.16, on its side: did **not** fit. The window is only about 639 dp
  high there (status and navigation bars), the headless checks had used 800.
  The amp panel and power amp were cut off and the tempo / preset buttons lay
  over them.
- Reworked for 0.2.17 (on its side only): tempo and previous / next preset
  moved to the foot of the rail, tabs to its top; amp columns 34 em wide so
  the six amp knobs stay on one row; photos at most 13 em high; chain 80 px
  (96 px from 760 px height); gear sizes from the window height. Measured in
  headless Chrome at 1138 × 639, 1280 × 800, 711 × 1066, 800 × 1280: amp and
  pedal pages fit (pedal page 11 px over at 711 × 1066 before the last trim).
- App 0.2.17 on the tablet, on its side: amp page and pedal page (Digital
  Delay) fit without scrolling; reconnected by itself after the update.
- Not looked at on the tablet: 0.2.17 upright (only 0.2.16), Controllers,
  the model pickers and sheets, dual-amp presets.
