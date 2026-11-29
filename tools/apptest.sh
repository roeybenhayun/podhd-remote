#!/bin/sh
# Run the UI self-test headlessly against a demo server:  tools/apptest.sh [BASEURL]
# (start it first:  .venv/bin/python bridge/server.py --demo)
BASE=${1:-http://localhost:8765}
CH="/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"
run() {
perl -e 'alarm 120; exec @ARGV' "$CH" --headless=new --disable-gpu --user-data-dir="${TMPDIR:-/tmp}/podhd-chrome" \
  --window-size=1700,1000 --virtual-time-budget=60000 --dump-dom "$BASE/selftest.html$1" 2>/dev/null \
  | sed 's/<[^>]*>//g' | grep -E '^(PASS|FAIL|RESULT)'
}
echo "-- HTTP transport"; run ""
echo "-- native (phone) transport"; run "?native"
echo "-- phone app without a bridge"; run "?offline"
