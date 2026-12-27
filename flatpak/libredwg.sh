#!/bin/bash
# Lädt GNU LibreDWG und baut nur dwg2dxf. Ergebnis liegt in $1 und wird wiederverwendet.
# Mit $2 = x86_64-w64-mingw32 entsteht dwg2dxf.exe für Windows.
set -euo pipefail
out=$1; host=${2:-}; ext=${host:+.exe}; v=0.13.3
sum=83f1f6e78a744777a481ff4520e4cef3f8ac4b2c1c25671077ca12fe81e8816e
[ -x "$out/dwg2dxf$ext" ] && [ -f "$out/COPYING" ] && exit 0
mkdir -p "$out"; tmp=$(mktemp -d); trap 'rm -rf "$tmp"' EXIT
curl -fsSL -o "$tmp/l.tar.xz" "https://github.com/LibreDWG/libredwg/releases/download/0.13.3/libredwg-0.13.3.tar.xz"
echo "$sum  $tmp/l.tar.xz" | sha256sum -c -
tar -xJf "$tmp/l.tar.xz" -C "$tmp"
cd "$tmp/libredwg-$v"
./configure --disable-shared --disable-bindings --disable-python --disable-docs --disable-werror ${host:+--host=$host} CFLAGS=-O2 > /dev/null
make -s -j"$(nproc)" -C src
make -s -C programs "dwg2dxf$ext" ${host:+LDFLAGS=-all-static}
"${host:+$host-}strip" -o "$out/dwg2dxf$ext" "programs/dwg2dxf$ext"
cp COPYING "$out/"
