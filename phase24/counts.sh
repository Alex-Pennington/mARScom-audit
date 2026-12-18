#!/bin/bash
set -euo pipefail
here=$(dirname "$0")
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
build() {
    c++ -O3 -std=c++17 -I"$1/P/src/appliance-core/src" "$here/counts.cpp" \
        "$1/bP/libpna_core.a" "$1/bP/libpna_ale.a" -l:libsqlite3.so.0 -lcrypto -lz -lexpat -ldl -pthread -o "$tmp/$2"
}
build "$1" prior
build "$2" candidate
echo 'build,rows,cpu_ns_per_read'
for version in prior candidate candidate prior prior candidate candidate prior; do
    "$tmp/$version" "$(mktemp -d "$tmp/db.XXXXXX")/test.db" | sed "s/^/$version,/"
done
