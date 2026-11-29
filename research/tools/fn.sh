#!/bin/sh
# Print the disassembly of one function from the editor binary.
# usage: research/tools/fn.sh 'L6GBCIComm::SendGBCIMsg' [disasm-file]
# The disassembly is produced with:  otool -tV "<editor binary>" | c++filt > disasm.txt
D="${2:-${PODHD_DISASM:-disasm.txt}}"
awk -v pat="$1" '
  /^[^ \t0-9].*:$/ { on = (index($0, pat) == 1) }
  on { print }
' "$D"
