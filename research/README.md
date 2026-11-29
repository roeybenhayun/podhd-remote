# Research

What was used to work out the protocol. None of it is needed to run the bridge
or the app. The story, step by step, is in `docs/journal/`.

- `tools/` — the scripts: reading the editor's binary (`macho.py`, `dump_*.py`,
  `gbci_inbound_table.py`), probing the running editor through `lldb`
  (`podprobe.py`, `podcmd.py`, `experiment.py`, `ui.py`), the webcam
  (`lcd_snap.py`, `snap_seq.py`, `cam_exposure.py`), and reading presets
  (`readback.py`, `tone.py`, `tonediff.py`, `export_presets.py`).
- `notes/static/` — the POD's USB descriptors and IO registry entry.
- `captures/` — message logs, edit-buffer dumps, photos of the POD's display,
  and screenshots of the Line 6 editor used as the baseline for the UI.

## What is not here

Line 6's own material is not in this repository: the editor's disassembly, its
symbol and string dumps, its language file, and the model table dumped from the
running editor. Several scripts read them. With your own copy of POD HD500 Edit
they can be made again:

    E="/Applications/Line6/POD HD500 Edit.app/Contents"
    nm "$E/MacOS/POD HD500 Edit" | c++filt > research/notes/static/editor-symbols.txt
    otool -tV "$E/MacOS/POD HD500 Edit" | c++filt > disasm.txt       # PODHD_DISASM=disasm.txt
    cp "$E/Resources/PODX4Edit.lang" research/notes/static/

The scripts were written for one machine (an Intel Mac, macOS 15, the 2018
build of the editor) and are kept as they were used. Paths inside the journals
are the ones from that time; the directories were reorganised before the
project was published (see `docs/journal/README.md`).
