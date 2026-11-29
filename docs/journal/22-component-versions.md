# 22 — A version per component

Date: 2026-11-21. Journal 21 §7 put one number (0.1.<all commits>) on both the
app and the bridge. The user: a change to the UI alone should not move the
bridge's version — "I would rather have versions for the major components.
App, bridge maybe also protocol?"

## What a version means now

| Component | What it covers | Number |
|---|---|---|
| App | the phone app and the UI it carries: `android/`, `app/static/` | 0.2.N, N = commits that touched those paths |
| Bridge | what runs on the box: `app/*.py`, `tools/podhd.py`, `tools/patch.py`, `tools/bridge/` | 0.2.N, counted the same way over its paths |
| Protocol | commands, state and the Bluetooth link between the two | `PROTOCOL`, MAJOR.MINOR, raised by hand; now 2.0 |

- `tools/version.sh app | bridge | protocol` is the one place that counts. A
  trailing `+` = uncommitted changes in that component.
- Counting commits per path was chosen over hand-kept numbers for app and
  bridge because nobody has to remember to raise them; the protocol number is
  by hand because it is a statement about compatibility, not about change.
  The user asked for the form "2.0": MAJOR for changes that break an older
  app or bridge, MINOR for additions; the app warns when MAJOR differs.
  Protocol 1.0 → 2.0 is retroactive: the `link` message and pairing (journals
  18, 21) are what an app before 0.1.32 / 0.1.36 does not speak.
- The 0.2 prefix only marks the new scheme (0.1.38 was the last of the old).
  Android's internal version code stays the total commit count, so newer
  builds keep installing over older ones.
- The bridge serves the web UI too; it reports which UI version it was
  deployed with (`ui_version`), and a browser shows that as "App".

## In the UI

Setup starts with **Versions**: App, Bridge, Protocol. In the phone app the
bridge line reads "not connected" without a live link, and a warning appears
when the bridge's protocol MAJOR number differs from the app's (not seen on a
device: there is no bridge with another number).

## Checks

- Self-tests 80 / 81 / 16, including "UI and bridge speak the same protocol
  version" (2.0).
