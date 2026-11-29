# 23 — The LCD's block cursor: not visible over USB

Date: 2026-11-21. The user noticed: selecting a block in the app does not move
the small triangle on the POD's LCD that points at a block, and asked whether
the bridge receives anything when the triangle is moved with the dial next to
the display ("you can start monitor and ask me to move").

## Tools added for this (bridge, read-only)

- `GET /api/trace?after=N` + `tools/podtrace.py HOST`: every message the POD
  sends to the bridge (replies and its own events), kept in memory, watchable
  while the bridge keeps serving the phone.
- `GET /api/snapshot`: a fresh read of the edit buffer (hex) and of globals
  0x00–0x3F. Takes a few seconds.
- Both are plain HTTP on the network side, not on the Bluetooth link.

## Test 1 — does the POD announce a cursor move?

Watcher running; the user moved the triangle right ×3, then left ×3.
Result: **no message at all** from the POD in that time (trace count stayed
at 12, the bridge's start-up reads). The trace was live: a `refresh` sent
right after appeared as message 13.

For comparison (journal 07): footswitches, amp knobs, the model knob, TAP and
the pedal all do produce messages.

## Test 2 — can the position be read?

Snapshot A, user moves the triangle two blocks right and leaves it, snapshot B.

- edit buffer: 0 of 4096 bytes differ;
- globals: 36 ids answer (00–02, 08, 09, 0B–29), none differs.
  (New by the way: which ids answer. 0x02 reads 0x1B8 = 440 — a tuning
  reference would fit; not verified. 03–07, 0A and 2A–3F: no answer.)

## Static side

The editor's message vocabulary (docs/protocol/README.md §5) has no message
about a selected block; its symbols mention cursor/focus only for its own
widgets. Not remembered or tested: whether the Line 6 editor moved the
triangle when a block was clicked there.

## Conclusion

With everything known so far the triangle is the POD's own screen state: not
announced, not readable, and no known message to set it. The app cannot
follow it or move it. What the app changes still lands on the right block,
because every message carries the block's slot number; the triangle only
decides what the POD's own knobs under the LCD act on.

Not tried: sending opcodes the editor never uses to look for a hidden
"select block" message. Some unknown opcodes may write stored data, so this
would be blind probing on the unit — only with the user's go-ahead.
