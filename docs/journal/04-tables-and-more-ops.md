# 04 — Model/parameter tables, preset switching, model loading (2026-11-18)

## Tables extracted

| File | Source | Content |
|---|---|---|
| `docs/protocol/models-fx.tsv` | static tables `*Models` + `PODX4Edit.lang` | 114 FX models: table, model id, FourCC, name |
| `docs/protocol/params-fx.tsv` | `FXModels` dumped from the **running** editor (`tools/dump_live.py`; the table is built by static initialisers, zero on disk) | 537 parameters: model, DSP load, knob/menu, param id, FourCC, name, 4 type words |
| `docs/protocol/models-amp-cab-mic.tsv` | static `AmpModels`, `CabModels`, `MicModels`, `MicModelsBass` | 91 amps (incl. "Pre" variants), 21 cabs, 8+8 mics, default cab/mic per amp, parameter FourCCs |

`FXModels` record = 0x31C bytes: 0x50 header (`modelId`, `float dspLoad`,
counts, UI geometry) + 6 knob records (0x4C) + 5 menu records (0x34).
In each parameter record word 1 is the value type (1 = float, 0 = int) and
word 4 is a display-format code. Codes seen: 1 (plain percent — 364 of the
knobs), 13 (modulation SPEED), 16 (delay TIME), 17, 20 (pitch), 9/10 (FX loop
send/return), 5, 6, 8…; menu `(0,0,7,4)` is TEMPO SYNC. The code → formatter
mapping (`Format_ms`, `Format_Hz`, `Format_dB`, `Format_TempoNote`, …) is
**not decoded yet**.

Parameter ids: knobs are `0x3F100000 + n`; TEMPO SYNC is `0x3F200000` (which is
why it has its own opcode 0x14); Smart Harmony uses `0x3F001801..3` and
`0x3F010001`.

## Experiments (all via the editor proxy, log `captures/02-probe.jsonl`)

### Preset switching

| Sent | Result |
|---|---|
| `0x27 [14]` alone | **Nothing.** Global 8 still 13, edit buffer unchanged. |
| `0x20 [0, 8, 14]` (set global 8) | Device replies `0x23 []`, then sends `0x2C [0]`, `0x27 [14]` and `0x01` + the new 4096-byte edit buffer ("SprechenSieBlues"). LCD shows "4C SprechenSieBlues" (`captures/exp02-preset/compare.jpg`). |
| `0x20 [0, 8, 13]` | Same sequence back; edit buffer byte-identical to the initial dump. |

So **preset select = set global parameter 8**; global 9 is the setlist.
`0x27`/`0x2C` are what the *device* uses to announce the change. The editor
sends all four (`0x2C`, `0x27`, `0x20 [0,9,s]`, `0x20 [0,8,p]`) and may then
push its own copy of the patch with WriteTone to `0xFFFFFFFF`.

**Retraction:** an earlier photo after `0x27 [14]` looked like "4C" to me. The
readback shows nothing changed; that was a misread of a blurry frame. Photos of
LCD text are only trusted when the readback agrees.

### Loading a model

`0x11 [0, 7, 0x0200000B]` (Red Comp into slot 7, previously Tube Comp):

- device sends `0x13 [0, 7, 1]`;
- readback: model id changed, parameters reset to Red Comp defaults
  (0.50, 0.71), heel/toe reset too; footswitch assignment and position kept.

Restored by reloading the stored preset (`0x20 [0, 8, 13]`), verified identical.

## Inbound opcodes now seen live

`0x01` tone data, `0x13` model enabled, `0x22` global value reply, `0x23`
ack of SetGlobalParam, `0x27` current preset, `0x2C` current setlist.

## State of the device

Nothing stored was written. The edit buffer was verified byte-identical to
stored preset 04B at the end of the session.
