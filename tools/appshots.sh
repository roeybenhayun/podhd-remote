#!/bin/sh
# Render views of the new UI with headless Chrome:  tools/appshots.sh OUTDIR [BASEURL]
# Needs bridge/server.py running. Uses the page's ?poll mode (state polling instead of the event stream).
OUT=${1:?output directory}; BASE=${2:-http://localhost:8765}
CH="/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"
mkdir -p "$OUT"
shot() { # name width height hash [phone]
  URL="$BASE/?poll#$4"
  [ -n "$5" ] && URL="$BASE/phone.html?w=$2&h=$3#$4"   # headless Chrome will not lay out narrower than ~500 px
  perl -e 'alarm 60; exec @ARGV' "$CH" --headless=new --disable-gpu --hide-scrollbars --user-data-dir="${TMPDIR:-/tmp}/podhd-chrome" \
    --window-size=$2,$3 --virtual-time-budget=3000 --screenshot="$OUT/$1.png" "$URL" >/dev/null 2>&1
  echo "$1 $(wc -c < "$OUT/$1.png") bytes"
}
shot tone-fx 1400 950 tone/fx4
shot tone-amp 1400 1100 tone/amp_a
shot tone-mixer 1400 950 tone/mixer
shot picker 1400 950 tone/fx4/picker
shot controllers 1400 1200 controllers
shot setup 1400 950 setup
shot presets 1400 1100 presets
shot phone-tone 412 880 tone/fx7 phone
shot phone-wah 412 880 tone/fx1 phone
shot phone-amp 412 880 tone/amp_a phone
shot phone-picker 412 880 tone/fx7/picker phone
shot phone-amppicker 412 880 tone/amp_a/amppicker phone
shot phone-cab 412 880 tone/amp_a/cab phone
shot phone-tempo 412 880 tone/fx7/tempo phone
shot phone-presets 412 880 presets phone
# tablet layout (journal 25): on its side and upright
shot tablet-land-fx 1280 800 tone/fx7
shot tablet-land-amp 1280 800 tone/amp_a
shot tablet-land-setup 1280 800 setup
shot tablet-fx 800 1280 tone/fx7
shot tablet-amp 800 1280 tone/amp_a
shot tablet-presets 800 1280 presets
# photos of the real gear (journal 14): a Tube Screamer, a Deluxe Reverb with its own cab, then the preset is re-read to drop those edits
MODEL() { /usr/bin/python3 -c "import json,sys;c=json.load(open('$(dirname "$0")/../ui/catalog.json'));n=sys.argv[1];print([m['id'] for g in c['fx_categories'] for m in g['models'] if m['name']==n][0] if sys.argv[2]=='fx' else [m['id'] for m in c[sys.argv[2]] if m['name']==n][0])" "$1" "$2"; }
CMD() { curl -s -X POST "$BASE/api/cmd" -d "$1" >/dev/null; }
if [ -f "$(dirname "$0")/../ui/gearimg.json" ]; then
  FXSLOT=$(curl -s "$BASE/api/state" | /usr/bin/python3 -c "import json,sys;print(json.load(sys.stdin)['patch']['fx'][2]['slot'])")
  CMD "{\"op\":\"model\",\"slot\":$FXSLOT,\"model\":$(MODEL Screamer fx)}"
  CMD "{\"op\":\"model\",\"slot\":0,\"model\":$(MODEL "Blackface 'Lux Nrm" amps)}"
  CMD "{\"op\":\"model\",\"slot\":1,\"model\":$(MODEL "1x12 Blackface 'Lux" cabs)}"
  sleep 1
  shot photo-pedal 1400 950 tone/fx3; shot photo-amp 1400 1100 tone/amp_a
  shot phone-photo-pedal 412 880 tone/fx3 phone; shot phone-photo-amp 412 880 tone/amp_a phone
  shot phone-photo-picker 412 880 tone/fx3/picker phone; shot phone-photo-amppicker 412 880 tone/amp_a/amppicker phone
  shot phone-photo-cab 412 880 tone/amp_a/cab phone; shot phone-photo-credits 412 880 setup phone
  # journal 15: a head on a 4x12, a wide rack unit, a combo that is its own cab
  CMD "{\"op\":\"model\",\"slot\":0,\"model\":$(MODEL "Hiway 100" amps)}"
  CMD "{\"op\":\"model\",\"slot\":1,\"model\":$(MODEL "4x12 Hiway" cabs)}"
  CMD "{\"op\":\"model\",\"slot\":$FXSLOT,\"model\":$(MODEL "Tri Chorus" fx)}"
  sleep 1
  shot phone-photo-stack 412 1500 tone/amp_a phone; shot phone-photo-rack 412 880 tone/fx3 phone
  CMD "{\"op\":\"model\",\"slot\":0,\"model\":$(MODEL "Super O" amps)}"
  CMD "{\"op\":\"model\",\"slot\":1,\"model\":$(MODEL "1x(6x9)Super O" cabs)}"
  CMD "{\"op\":\"model\",\"slot\":$FXSLOT,\"model\":$(MODEL "Tube Drive" fx)}"
  sleep 1
  shot phone-photo-combo 412 880 tone/amp_a phone; shot phone-photo-pedal2 412 880 tone/fx3 phone
  shot phone-photo-picker2 412 880 tone/fx3/picker phone; shot phone-photo-amppicker2 412 880 tone/amp_a/amppicker phone
  CMD '{"op":"reload"}'; sleep 1
fi
# a dual-path preset (2 / 01D PedalVerb in the factory set), then back to where we were
sel() { curl -s -X POST "$BASE/api/cmd" -d "{\"op\":\"select\",\"setlist\":$1,\"preset\":$2}" >/dev/null; sleep 1; }
NOW=$(curl -s "$BASE/api/state" | sed -n 's/.*"setlist": \([0-9]*\), "preset": \([0-9]*\).*/\1 \2/p')
sel 1 3; shot dual-path 1400 950 tone/fx6; shot phone-dual-path 412 880 tone/mixer phone
sel $NOW
