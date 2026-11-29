# 10 — Units, menus, mixer and system parameters (2026-11-18)

Editor online, probe attached, UI driven with `tools/ui.py` / `tools/uirun.py`
(runs a list of clicks/drags and prints what each made the editor send).

## Units — from the binary, checked against the UI

`SetKnobEditPropertiesFromType(knob, edit, code, …)` is a switch over the
display code stored in each `FXModels` parameter record. Each case sets an
integer range, a parameter curve, a display curve and a formatter.
`tools/dump_formats.py` walks the jump table and recovers the arguments →
`docs/protocol/display-formats.tsv`.

- Every curve in use is linear (`LinearCurve`; `DelayTimeCurve` is the same
  arithmetic), so `display = lo + raw × (hi − lo)`.
- Examples: code 16 = 20–2000 ms, 13 = 0.1–15 Hz, 5 = ±12 dB, 20 = ±24
  (pitch heel/toe), default = 0–100 %.
- Check against the UI: Digital Delay TIME raw 0.1039 → 225.7 → shown
  "225 ms"; Analog Chorus SPEED raw 0.0136 → 0.303 → shown "0.3 Hz".

`SetMenuPropertiesFromType` does the same for menus (30 types);
`tools/dump_menus.py` → `docs/protocol/menu-types.tsv`, labels resolved through
`PODX4Edit.lang` (`GetString('MENU', id)`). Type 4 is the tempo-sync note list.
Correction to journal 08: the value 5 I sent there was "1/2 triplet".

`tools/annotate_params.py` joins both onto the parameter table →
`docs/protocol/params-fx-units.tsv`.

## Pop-up menus

They are drawn inside the main window, so the in-process screenshot shows
them. Geometry: first item 31 px below the control centre, 34 px per item
(screenshot pixels). CH/VIB → Vibrato sent `0x2D [0, 9, 1, 0x3F100002, 1.0]`,
back to Chorus sent 0.0.

## System parameters

`L6X4E_Patch::SetSysParam` is a switch over ids 0x00–0x68 that stores each
value at a fixed patch offset → `tools/dump_sysparams.py` →
`docs/protocol/sysparams.tsv`. This also decodes most of the patch tail.
Names by operating the UI (`docs/protocol/sysparam-names.tsv`):

| UI control | Message |
|---|---|
| Mixer path A/B fader | `0x16 [0, 1, 0x2C/0x2D, dB]` (2.5 → 8.0 dB for 30 px) |
| Mixer path A/B pan | `0x16 [0, 1, 0x2E/0x2F, −1…+1]` |
| E.R. knob | `0x16 [0, 1, 0x32, 0…1]` |
| Cab LOW CUT / RES LEVEL / THUMP / DECAY | `0x16 [0, 1, 0x57 / 0x59 / 0x5B / 0x5D, 0…1]` |
| Input 1 source | `0x16 [0, 0, 0x36, v]`: 1 Guitar, 2 Mic, 3 Aux, 5 Guitar+Aux, 6 Guitar+Variax, 7 Guit+Aux+Varx, 8 Variax, 9 Variax Mags |
| Input 2 source | `0x16 [0, 0, 0x37, v]`: 0 Same, 1 Guitar |
| Guitar In-Z | `0x16 [0, 0, 0x55, 0…8]` |
| Amp MASTER / SAG / HUM / BIAS / BIAS X | `0x2D` on slot 0, ids `0x3F10000B / 08 / 07 / 09 / 0A` |

## Mistake: a device-wide setting changed by a blind click

I assumed the INPUTS SETUP menu was ordered [Global, Preset]; it is [Preset,
Global]. My "restore" click therefore switched the POD to **Global** inputs
(`0x20 [0, 0x0E, 1]`), and the editor also set global input 2 to Guitar
(`0x20 [0, 0x10, 1]`). Noticed from the messages, confirmed on a screenshot,
and put back through the UI (`0x20 [0, 0x10, 0]`, `0x20 [0, 0x0E, 0]`).
Verified by reading the globals: 0x0E = 0, 0x0F = 7, 0x10 = 0, 0x11 = 7 — the
values the editor had read at connect time.

Rule from now on: look at a menu before choosing from it, and treat anything
outside the FX/AMPS panels as possibly device-wide.

Also: knobs already at their maximum ignore the "up" drag, so the "back" drag
moved them (path A pan → 80 %L, MASTER → 90 %). Both were put back.

## State at the end

Edit buffer byte-identical to stored preset 04B (`readback.py --diff` against
the backup); globals as above. Not explored: Variax, L6 LINK, DT, MIDI assign,
footswitch assign, trails / tempo-sync utilities (possibly device-wide).
