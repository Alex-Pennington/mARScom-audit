#!/bin/bash
set -euo pipefail
src=$(realpath "$1")/src
tmp=$(mktemp -d)
trap 'rm -f "$tmp"/{roster.inc,generated.inc,probe}; rmdir "$tmp"' EXIT
qt=${QT_BASE:-/usr}
inc=$qt/include/$(gcc -dumpmachine)/qt5
flags=("-I$inc" "-I$src/cp" "-I$src/smlinux" "-I$tmp")
for module in Core Gui Network Widgets Concurrent SerialPort Xml Sql PrintSupport; do
    flags+=("-I$inc/Qt$module")
done
for h in classmodem classconvertbaudot classxml classmessage classmessagequeue;do
    "$qt/lib/qt5/bin/moc" "$src/cp/$h.h" >> "$tmp/generated.inc"
done
# Compile the pinned roster lookup without its GUI and network dependencies.
sed -n '/^QColor clsRoster::Color()/,/^void clsRoster::add(/ { /^void clsRoster::add(/!p; }
         /^bool clsRoster::searchCS /,/^}/p' "$src/smlinux/classroster.cpp" > "$tmp/roster.inc"
g++ -std=c++17 -O2 -fPIC -ffunction-sections -fdata-sections -Wl,--gc-sections "${flags[@]}" \
   "$(dirname "$0")/legacy.cpp" -l:libQt5Core.so.5 -l:libQt5Gui.so.5 -l:libQt5Widgets.so.5 \
   -l:libQt5Network.so.5 -o "$tmp/probe"
"$tmp/probe"
