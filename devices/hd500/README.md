# POD HD500 control protocol — reference

Everything known about how a host controls a Line 6 POD HD500 over USB,
distilled from the journal (`docs/journal/`). It is meant to be enough to write
a client from scratch; `devices/hd500/protocol.py` (transport + messages) and
`devices/hd500/patch.py` (patch buffer) are the reference implementations.

The link between the phone app and the bridge (Bluetooth LE, JSON commands) is a
separate layer on top of this: `docs/link-protocol.md`.

Each statement carries how it is known:

| Tag | Meaning |
|---|---|
| **[live]** | sent to / received from the hardware and confirmed (readback of the edit buffer, LCD, LED or the Line 6 editor's display) |
| **[data]** | consistent across all 512 presets read from the unit |
| **[static]** | read from the Line 6 editor / driver binaries only, never exercised |
| **[inferred]** | a deduction that fits the evidence but was not tested directly |

Contents: [1 Transport](#1-transport) · [2 Message](#2-message) ·
[3 Addressing](#3-addressing) · [4 Host → device](#4-operations-host--device) ·
[5 Device → host](#5-messages-from-the-device) · [6 Sequences](#6-typical-sequences) ·
[7 Patch buffer](#7-patch-buffer-0x1000-bytes) · [8 Signal path](#8-signal-path-the-position-word) ·
[9 System parameters](#9-system-parameters) · [10 Globals](#10-device-wide-globals) ·
[11 Values](#11-values-units-and-menus) · [12 Identifiers and tables](#12-identifiers-and-tables) ·
[13 Unknown](#13-not-known--not-tested) · [14 Cautions](#14-cautions)

---

## 1. Transport

| | |
|---|---|
| Device | USB `0e41:414d` (Line 6 POD HD500), high speed |
| Interface | 1 ("User") — vendor specific |
| Endpoints | bulk OUT `0x01`, bulk IN `0x81`, max packet 512 |
| Setup | none: no control requests, no handshake, no keep-alive **[live]** |

The audio/MIDI interfaces are separate and not needed for control.

### Fragments **[live]**

A message (section 2) is a byte string. On the wire it is cut into fragments;
each fragment is a 4-byte prefix followed by its payload:

```
byte 0   payload length of this fragment
byte 1   0
byte 2   0x01 = first fragment of a message, 0x04 = continuation
byte 3   0
```

| Direction | Payload per fragment | How it is sent |
|---|---|---|
| device → host | ≤ 60 bytes | one 64-byte bulk packet per fragment |
| host → device | ≤ 252 bytes (`0xFC`) | the fragment stream is written in 64-byte bulk transfers (what the Line 6 driver does; other sizes were not tried) |

The receiver knows a message is complete from the word count in its first word:
total bytes = `4 + 4 × (word0 & 0xFFFF)`.

A 4 KB patch write is 4108 message bytes = 17 fragments = 4176 bytes on the wire.
A patch read arrives as 69 packets.

### Host notes (macOS)

The Line 6 driver (`com.line6.driver.xtaudio`) owns interface 1 while attached.
`sudo kextunload -b com.line6.driver.xtaudio` reports "kext is in use or
retained" but does detach it, after which libusb can claim the interface.
Read with one long-lived reader and a fixed ~1 s timeout: short per-call
timeouts make libusb abort the pipe on macOS and lose data during bursts
(expression pedal). Details: journals 06, 07, 09.

---

## 2. Message

Little-endian 32-bit words **[live]**.

```
word 0   (dst << 24) | (0x0A << 16) | number_of_words_that_follow
word 1   (opcode << 24) | (src << 8) | seq
word 2…  arguments (and, for patch transfers, 0x1000 bytes = 1024 words of patch data)
```

| Field | Value |
|---|---|
| host id | `0x05` |
| device id | `0x40` |
| type | `0x0A` always |
| seq | `0x01` always (the editor never changes it; replies carry `0x01` too) |

Host → device: `dst = 0x40`, `src = 0x05`. Device → host: `dst = 0x05`,
`src = 0x40` (so a patch reply starts `01 04 0a 05  01 40 00 01`).

Argument values are unsigned 32-bit integers or IEEE-754 single floats.
Messages that carry a parameter value include a `type` word: `0` = integer,
`1` = float.

### Worked examples (complete wire bytes, one fragment each)

```
Read global 8 (current preset)          0c 00 01 00 | 02 00 0a 40 | 01 05 00 21 | 08 00 00 00
  reply: type 0, id 8, value 13         14 00 01 00 | 04 00 0a 05 | 01 40 00 22 | 00 00 00 00 | 08 00 00 00 | 0d 00 00 00

Read the edit buffer                    0c 00 01 00 | 02 00 0a 40 | 01 05 00 00 | ff ff ff ff

Bypass FX4 (slot 7)                     14 00 01 00 | 04 00 0a 40 | 01 05 00 13 | 00 00 00 00 | 07 00 00 00 | 00 00 00 00

Set FX4 parameter 0x3F100001 to 0.5     1c 00 01 00 | 06 00 0a 40 | 01 05 00 2d | 00 00 00 00 | 07 00 00 00 | 01 00 00 00 | 01 00 10 3f | 00 00 00 3f

Tempo 96.0 BPM                          18 00 01 00 | 05 00 0a 40 | 01 05 00 16 | 00 00 00 00 | 01 00 00 00 | 17 00 00 00 | 00 00 c0 42
```

---

## 3. Addressing

**Slot ids** (in messages) **[live]**

| Slot | Block |
|---|---|
| 0 | amp A |
| 1 | cab A |
| 2 | amp B |
| 3 | cab B |
| 4 … 11 | FX 1 … FX 8 |

The patch buffer stores the blocks in a different order (section 7).

**Preset index**: `(setlist << 16) | preset`, setlist 0–7, preset 0–63
(preset `p` is shown as bank `p / 4 + 1`, letter `ABCD[p % 4]`: 13 = "04B").
`0xFFFFFFFF` is the **edit buffer** — the sound currently loaded, including
unsaved changes.

---

## 4. Operations, host → device

`f` marks a float argument. "Reply" is what the device sends back; "—" means
it sends nothing, so success is checked by reading the edit buffer.

### Confirmed on the hardware **[live]**

| Op | Arguments | Does | Reply |
|---|---|---|---|
| `0x00` | `[index]` | read a stored preset or the edit buffer | `0x01` + 0x1000 bytes |
| `0x02` | `[0xFFFFFFFF]` + 0x1000 bytes | replace the edit buffer (not stored) | `0x03 [status]`, 0 = ok |
| `0x02` | `[(setlist<<16)\|preset]` + 0x1000 bytes | **overwrite a stored preset** **[live]** (journal 26) | `0x03 [0]` after about 0.15 s. Nothing else is sent; the edit buffer, the current preset and the other slots stay as they are |
| `0x11` | `[0, slot, modelId]` | load a model into a slot; the unit fills in that model's default parameters | `0x13 [0, slot, 1]` |
| `0x13` | `[0, slot, 0\|1]` | bypass / enable a block | — |
| `0x14` | `[0, slot, note]` | tempo-sync note for the block (0 = off; table in section 11). Sets slot `hdr[1]`; with a note the time parameter is recomputed from the tempo | — |
| `0x16` | `[0, type, id, value]` | set a system parameter (section 9): tempo, mixer, inputs, mic, cab | — |
| `0x20` | `[0, id, value]` | set a device-wide global (section 10); ids 8 and 9 select preset / setlist | `0x23`, and for 8/9 also `0x2C [setlist]`, `0x27 [preset]`, `0x01` + new edit buffer |
| `0x21` | `[id]` | read a global | `0x22 [type, id, value]` |
| `0x28` | `[setlist]` | read a setlist name | `0x29 [setlist, 16 chars as 4 words]` |
| `0x2D` | `[0, slot, type, paramId, value]` | set a block parameter — the normal "turn a knob" message | — |
| `0x2E` | `[0, slot, type, paramId, value]` | pedal **heel** (minimum) value of a parameter | — |
| `0x2F` | `[0, slot, type, paramId, value]` | pedal **toe** (maximum) value | — |
| `0x30` | `[0, slot, 0, paramId, controller]` | assign a pedal to a parameter: 0 none, 1 EXP-1, 2 EXP-2 | when assigning: `0x2D/0x2E/0x2F` for every parameter on that pedal (the unit re-applies the pedal position) |

Things with no dedicated message are done by editing a copy of the edit buffer
and writing it back with `0x02 [0xFFFFFFFF]` — this is what the Line 6 editor
does for moving a block **[live]**. `bridge/hub.py` does the amp position,
footswitch assignment and preset name the same way; those three have only been
run against the simulator so far (fields: sections 7 and 8).

### Known from the binaries, not confirmed

| Op | Arguments | Meaning | Status |
|---|---|---|---|
| `0x12` | `[0, from, to]` | MoveModel | **[live]: does nothing** in any argument form tried; the editor never calls it |
| `0x15` | `[0, slot, type, paramId, value]` | older SetModelParam | **[static]** (`0x2D` is what the editor uses) |
| `0x27` | `[index]` | SetCurrentPatch | **[static]** (selecting through global 8 works) |
| `0x2A` | `[setlist, 16 chars as 4 words]` | SetSetlistName | **[static]** never sent; changes stored data |
| `0x2C` | `[setlist]` | SetCurrentSetlist | **[static]** (selecting through global 9 works) |
| `0x31` | `[0, slot, value]` | parameter `0x3F200030` special case | **[static]** |
| `0x32` | `[0, slot, value]` | parameter `0x3F200018` special case | **[static]** |
| `0x34` | 9 arguments | MIDI controller assignment | **[static]** layout not decoded |

---

## 5. Messages from the device

### Replies

| Op | Arguments | Reply to |
|---|---|---|
| `0x01` | 0x1000 bytes of patch, no argument words | `0x00`; also pushed after a preset/setlist change |
| `0x03` | `[status]` | `0x02` |
| `0x22` | `[type, id, value]` | `0x21` |
| `0x23` | — | `0x20` |
| `0x29` | `[setlist, 4 words of name]` | `0x28` |

### Unprompted — things done on the pedalboard **[live]**

| Cause | Message |
|---|---|
| Footswitch toggles a block | `0x13 [0, slot, 0\|1]` |
| Knob turned (amp or effect) | `0x2D [0, slot, type, paramId, value]`, streamed while turning |
| Model changed on the unit | `0x11 [0, slot, modelId]` then `0x13 [0, slot, 1]` |
| Expression pedal moved | `0x35 [0, controller, f 0.0–1.0]`, ~55–100 messages/s (controller 2 seen for the on-board pedal in a patch where it drives EXP-2) |
| Tap tempo | `0x16 [0, 1, 0x17, f BPM]` |
| Preset or setlist changed | `0x2C [setlist]`, `0x27 [preset]`, `0x01` + new edit buffer |

Nothing is sent for: the MASTER knob (not part of a patch), bank up/down
(they only arm a bank), the pedal toe switch.

### Named in the editor, never observed **[static]**

`0x24` tuner, `0x25`/`0x26` amp clip, `0x2B` completion of a pending request,
`0x33` DSP overload, `0x34` MIDI assignment change, `0x36` current tone name
change, `0x20` global change, `0x32` short parameter change.

---

## 6. Typical sequences

**Connect and mirror the unit**

1. `0x21 [9]` → setlist, `0x21 [8]` → preset.
2. `0x28 [0…7]` → the eight setlist names.
3. `0x00 [0xFFFFFFFF]` → edit buffer (what is sounding now).
4. Optional: `0x00 [(setlist<<16)|preset]`; if it differs from the edit buffer
   the preset has unsaved edits.

**Change something**: send the message, and apply the same change to the local
copy of the buffer. No acknowledgement comes back for most edits.

**Stay in sync**: apply every unprompted message (section 5) to the local copy.
After `0x11`, `0x14` and `0x30` re-read the edit buffer: the unit changes more
than the one field (default parameters, recomputed delay time, pedal values).

**Change preset**: `0x20 [0, 8, preset]`; the new edit buffer arrives by itself.

**Full backup**: `0x00` for all 8 × 64 indexes (about 20 s).

**Save**: read the edit buffer (`0x00 [0xFFFFFFFF]`), write it to the slot
(`0x02 [(setlist<<16)|preset]`), read the slot back to check. To another slot
than the current one: select it afterwards, the unit does not follow by itself.

**Revert**: select the current preset again (`0x20 [0, 8, preset]`).

---

## 7. Patch buffer (0x1000 bytes)

The same layout is used for stored presets and the edit buffer.

```
0x000  name: 16 characters, space padded, then 16 zero bytes (32-byte field)
0x020  u32 0x0001000C, u32 0                     (constant in every preset seen)
0x028  12 block records of 0x100 bytes
0xC28  984 bytes of system parameters (section 9)
```

### Block records

Order in the buffer — **not** the slot-id order:

| Record | Offset | Block | Slot id |
|---|---|---|---|
| 0 | `0x028` | amp A | 0 |
| 1 | `0x128` | amp B | 2 |
| 2 | `0x228` | cab A | 1 |
| 3 | `0x328` | cab B | 3 |
| 4 … 11 | `0x428 + 0x100 × (n−1)` | FX n (1 … 8) | 3 + n |

Each record:

```
+0x00  u32  model id                 (empty FX 0x020DFFFF, empty amp 0x0007FFFF: low word 0xFFFF = empty)
+0x04  u32  position word            (section 8)
+0x08  u8   hdr[0]  enabled 0/1
+0x09  u8   hdr[1]  tempo-sync note  (0 = off)
+0x0C  u8   hdr[4]  footswitch       0 none, 1–8 = FS1–FS8, 9 = pedal toe switch
+0x0F  u8   hdr[7]  number of parameter records in use
+0x10  12 parameter records of 20 bytes
```

`hdr[2]`, `hdr[3]`, `hdr[5]`, `hdr[6]` are not understood (an amp record shows
`hdr[3] = 1`, `hdr[6] = 2`); leave them as read.

Parameter record:

```
+0x00  u32  parameter id
+0x04  f32 or u32  value
+0x08  f32  heel value   (pedal minimum; equals the value when no pedal is assigned)
+0x0C  f32  toe value    (pedal maximum)
+0x10  u8   controller   0 none, 1 EXP-1, 2 EXP-2
+0x11  3 bytes, leftovers (not data)
```

Parameters are addressed by id, not by position. Which ids a model has, and
whether each is float or integer: `params-fx-units.tsv`.

Cab records hold the cab parameters as their first four parameter values,
which is why those appear as system parameters at `0x23C`, `0x250`, … (section 9).

---

## 8. Signal path: the position word

`position = (5 << 24) | (zone << 16) | order`
**[live: compared by eye with the Line 6 editor's signal-flow display for five presets with different routings; [data]: all 512 presets decode]**

```
IN ─ zone 0 ─┬─ zone 1 ─ (amp A) ─ zone 3 ─┬─ mixer ─ zone 5 ─ OUT
             └─ zone 2 ─ (amp B) ─ zone 4 ─┘
```

| Zone | Holds |
|---|---|
| 0 | FX before the split |
| 1 / 2 | FX in path A / path B, before the amp |
| 3 / 4 | FX in path A / path B, after the amp |
| 5 | FX after the mixer |
| 7 | amp A and cab A |
| 8 | amp B and cab B |

**FX blocks**: `order` is a number 0–7, unique across all eight FX records
(empty ones included). Within a zone, blocks run in ascending order.
Writing a buffer in which the eight orders were re-issued 0–7 zone by zone is
accepted and reads back unchanged **[live]**.

**Amp A** (zone 7) — the low word selects where the amp sits:

| Amp A position word | Cab A | Amp position |
|---|---|---|
| `0x05070005` | `0x05070006` | before the split |
| `0x05070000` | `0x05070003` | in path A — the dual-amp layout; amp B is then in path B |
| `0x05070007` | `0x05070008` | after the mixer |

**Amp B**: always `0x05080000`, cab B `0x05080003`.

To move a block: change position words in a copy of the edit buffer and write
it with `0x02 [0xFFFFFFFF]`.

---

## 9. System parameters

Per-preset settings outside the blocks. Set with `0x16 [0, type, id, value]`
(type 1 float, 0 integer); each id is one field of the patch buffer. All 91 ids
with offset and type: `sysparams.tsv`; names: `sysparam-names.tsv`.

| id | Offset | Type | Meaning | Status |
|---|---|---|---|---|
| `0x17` | `0xD58` | float | tempo, BPM, 30–240 | **[live]** |
| `0x2C` / `0x2D` | `0xD64` / `0xD68` | float | mixer level path A / B, **in dB** (the editor's fader runs −∞ … +12; the value it sends for −∞ was not captured) | **[live]** |
| `0x2E` / `0x2F` | `0xD5C` / `0xD60` | float | mixer pan path A / B, −1.0 left … +1.0 right | **[live]** |
| `0x32` / `0x33` | `0xD4C` / `0xD54` | float | amp A / B early reflections, 0–1 | A **[live]**, B **[static]** |
| `0x34` / `0x35` | `0xFF8` / `0xFF9` | u8 | amp A / B microphone, index into the mic table | **[static]**, value matches the editor |
| `0x36` | `0xFFE` | u8 | input 1 source: 1 Guitar, 2 Mic, 3 Aux, 5 Guitar+Aux, 6 Guitar+Variax, 7 Guitar+Aux+Variax, 8 Variax, 9 Variax Mags | **[live]** |
| `0x37` | `0xFFF` | u8 | input 2 source: 0 Same, otherwise as input 1 | **[live]** for 0, 1 |
| `0x55` | `0xDD2` | u8 | guitar in-Z: 0 Auto, 1 22K, 2 32K, 3 70K, 4 90K, 5 136K, 6 230K, 7 1M, 8 3.5M | **[live]** |
| `0x57` / `0x58` | `0x23C` / `0x33C` | float | cab A / B LOW CUT, 0–1 | A **[live]** |
| `0x59` / `0x5A` | `0x250` / `0x350` | float | cab A / B RES LEVEL | A **[live]** |
| `0x5B` / `0x5C` | `0x264` / `0x364` | float | cab A / B THUMP | A **[live]** |
| `0x5D` / `0x5E` | `0x278` / `0x378` | float | cab A / B DECAY | A **[live]** |
| `0x0F`, `0x10`, `0x15`, `0x56`, `0x60` | see table | u8 | Variax settings (model, tuning, …) — not separated | **[static]** |

---

## 10. Device-wide globals

Not part of a preset. Read `0x21 [id]`, set `0x20 [0, id, value]`.

| id | Meaning | Status |
|---|---|---|
| `0x08` | current preset 0–63 (setting it loads the preset) | **[live]** |
| `0x09` | current setlist 0–7 (setting it loads the same preset number there) | **[live]** |
| `0x0E` | inputs setup: 0 = per preset, 1 = global | **[live]** |
| `0x0F` / `0x10` | global input 1 / 2 source (values as section 9) | **[live]** |
| `0x11` | global guitar in-Z | **[live]** |

Setting `0x0E`–`0x11` changes how **every** preset behaves until set back.

Ids that answer a read on the unit: 00–02, 08, 09, 0B–29 (journal 23); the others in 00–3F do not.
`0x02` reads 440 (meaning not verified).

**The LCD's block cursor** (the triangle moved with the 4-way dial) is not part of any of this: the
unit sends nothing when it moves, and neither the edit buffer nor a global changes (journal 23).

---

## 11. Values, units and menus

**Knobs** are floats 0.0–1.0 on the wire. The displayed value is linear:
`display = lo + raw × (hi − lo)`, with `lo`, `hi` and the unit given by the
parameter's display code (`display-formats.tsv`; per parameter in
`params-fx-units.tsv`). **[static, spot-checked live: raw 0.1039 → "225 ms", raw 0.0136 → "0.3 Hz"]**

| Code | Range | Used for |
|---|---|---|
| default, 3, 12 | 0–100 % | most knobs |
| 5 / 6 / 7 | ±12 / ±11 / ±18 dB | EQ gains |
| 8 / 9 / 10 | −96–0 / −80–0 / 0–24 dB | thresholds, gains |
| 11 / 15 / 26 | 75–1400 / 0–3520 / 20–500 Hz | frequencies |
| 13, 14 | 0.1–15 Hz | modulation speed |
| 16 / 17 / 18 / 19 | 20–2000 / 0–200 / 0–800 / 0–4000 ms | delay and pre-delay times |
| 20 | ±24 | pitch heel / toe |
| 22 | 100 % L – 100 % R | effect pan |
| 27 | 5–20 kHz, top = Off | high cut |

**Menus** (`menu-types.tsv` lists the options of the 30 menu types):

- integer parameters send the option's value as an integer (Smart Harmony KEY, SCALE, SHIFT);
- float parameters send `index / (n − 1)`: two-item menus send 0.0 / 1.0
  **[live]**; larger ones **[data]** — Pattern Tremolo STEP (Mute, 1–16, Full,
  Skip = 19 items) only ever holds multiples of 1/18 in the 512 presets.
- Synth-O-Matic WAVE (type 7) and Seeker STEPS (type 19) have generated numeric
  items and are not decoded.

**Tempo-sync notes** (`0x14`, slot `hdr[1]`) **[message live with 0 and 5; the note table is static]**:

| Value | Note | Value | Note |
|---|---|---|---|
| 0 | off | 9 / 10 / 11 | 8th dotted / straight / triplet |
| 2 | whole | 12 / 13 / 14 | 16th dotted / straight / triplet |
| 3 / 4 / 5 | half dotted / straight / triplet | 15 / 16 / 17 | 32nd dotted / straight / triplet |
| 6 / 7 / 8 | quarter dotted / straight / triplet | 18 / 19 / 20 | 64th dotted / straight / triplet |

**Amp parameters** (slot 0 or 2, all floats 0–1 shown as 0–100 %) **[live]**:

| id | Name | id | Name |
|---|---|---|---|
| `0x3F100000` | BASS | `0x3F100007` | HUM |
| `0x3F100001` | MID | `0x3F100008` | SAG |
| `0x3F100002` | TREBLE | `0x3F100009` | BIAS |
| `0x3F100003` | DRIVE | `0x3F10000A` | BIAS X |
| `0x3F100004` | PRESENCE | `0x3F10000B` | MASTER |
| `0x3F100005` | CH VOL | | |

---

## 12. Identifiers and tables

| Kind | Id pattern | Table |
|---|---|---|
| FX model | `0x02CC00NN`; CC = category: 00 dynamics, 02 delay, 03 modulation, 04 reverb, 05 distortion, 06 wah, 07 volume/pan, 08 FX loop, 09 pitch, 0A filter, 0C preamp + EQ | `models-fx.tsv` (114) |
| Amp model | `0x000700NN` | `models-amp-cab-mic.tsv` (91, with default cab and mic) |
| Cab model | `0x010700NN` | same file (21) |
| Microphone | index 0–7; separate name lists for guitar and bass cabs | same file |
| FX knob | `0x3F1000NN` | `params-fx-units.tsv` (537 rows) |
| Tempo-sync entry | `0x3F200000` (shown as a parameter by the editor, sent with `0x14`) | same |
| Pitch parameters | `0x3F0018NN` (integer menus), `0x3F010001` (MIX) | same |

Files in `tables/` (tab separated):

| File | Columns |
|---|---|
| `models-fx.tsv` | table name, model id, FourCC, display name |
| `models-amp-cab-mic.tsv` | table name, id, FourCC, name, default cab id, default mic index, parameter FourCCs |
| `params-fx.tsv` | model id, model name, DSP cost, kind (knob/menu), parameter id, FourCC, name, value type (1 float, 0 integer), two uninterpreted fields, display code (knob) or menu type (menu) |
| `params-fx-units.tsv` | the same plus a readable range/unit or the menu options |
| `display-formats.tsv` | display code → raw range, curve, displayed range, formatter |
| `menu-types.tsv` | menu type → number of items, `value=label` list |
| `sysparams.tsv` | system parameter id → patch offset, type, name |
| `sysparam-names.tsv` | the named system parameters and how each name was established |

A machine-readable join of all of these is `ui/catalog.json`
(built by `tools/build_catalog.py`). All 512 presets of the unit, raw and
decoded, are in `devices/hd500/presets/`.

---

## 13. Not known / not tested

- **Storing**: a stored preset written with `0x02` reads back identically and
  is loaded when the preset is selected (journal 26); whether it is still there
  after the POD has been switched off and on has not been looked at yet.
  Renaming a setlist (`0x2A`) has never been sent.
- Variax, L6 LINK and DT-amp settings: the ids are in `sysparams.tsv` without
  names (`0x00`–`0x0E`, `0x30`/`0x31`, `0x38`–`0x54`, and the five Variax ids).
- MIDI assignment (`0x34`, 9 arguments).
- The editor's own messages for footswitch assignment and for removing a block
  (we write the edit buffer / load the empty model instead).
- Tuner, looper, toe switch, amp-clip and DSP-overload messages.
- Slot header bytes 2, 3, 5, 6.
- Which cabs use the bass microphone names.
- Synth-O-Matic WAVE and Seeker STEPS value encoding.
- Which physical pedal is controller 1 and which is 2 in `0x35`.
- Whether a moved block is audibly in its new place (only readback was checked).

## 14. Cautions

- `0x02` with any index other than `0xFFFFFFFF` overwrites a stored preset,
  without any question. Keep a backup (`devices/hd500/presets/`; the bridge makes its own,
  `backups/original`, before it stores anything).
- Globals `0x0E`–`0x11` are device-wide, not per preset.
- Everything else here only changes the edit buffer; reselecting the preset
  (`0x20 [0, 8, preset]`) discards it.
