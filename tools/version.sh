#!/bin/sh
# Version of one component:   tools/version.sh app | bridge | protocol
#
#   app       the phone app and the UI it carries (android/, ui/)
#   bridge    what runs on the bridge box (bridge/, devices/hd500/protocol.py, devices/hd500/patch.py)
#   protocol  the link between the two (PROTOCOL in bridge/versions.py, raised by hand - see there)
#
# app and bridge are 0.3.<number of commits that touched that component>, so a change to the UI alone
# moves the app's number and leaves the bridge's where it was. A trailing "+" means the component has
# changes that are not committed yet. (0.1.N, before journal 22, was one counter for everything; 0.2.N was counted in the
# repository this one was published from, before the directories were reorganised.)
cd "$(dirname "$0")/.." || exit 1
count() {
    n=$(git rev-list --count HEAD -- "$@" 2> /dev/null) || { echo unknown; return; }
    if [ -n "$(git status --porcelain -- "$@" 2> /dev/null)" ]; then echo "0.3.$n+"; else echo "0.3.$n"; fi
}
case "$1" in
app)      count android ui ':!ui/selftest.html' ':!ui/phone.html' ;;
bridge)   count bridge devices/hd500/protocol.py devices/hd500/patch.py ;;
protocol) sed -n 's/^PROTOCOL = "\([0-9.]*\)".*/\1/p' bridge/versions.py ;;
*)        echo "usage: $0 app | bridge | protocol" >&2; exit 2 ;;
esac
