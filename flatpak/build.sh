#!/bin/bash
# Baut BuildWatch.flatpak. Braucht flatpak, ostree und Python 3.13 mit pip (PYTHON=...).
# Zusätzlich curl, unzip und zstd, für dwg2dxf gcc und make.
# Die Laufzeit org.freedesktop.Platform//25.08 muss zum Bauen nicht installiert sein.
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd); root=$(dirname "$here")
py=${PYTHON:-python3.13}; id=io.github.timompf.BuildWatch
b=$root/build; t=$b/tree; lib=$t/files/lib/buildwatch; share=$t/files/share
rm -rf "$b"; mkdir -p "$lib" "$t/files/bin" "$share"
"$py" -m pip install -q --no-compile --only-binary=:all: --python-version 3.13 \
  --platform manylinux_2_34_x86_64 --platform manylinux_2_28_x86_64 --platform manylinux2014_x86_64 \
  --target "$lib" -r "$here/requirements.txt"
rm -rf "$lib/bin"
"$py" "$here/prune.py" "$lib/PySide6"
"$here/krb5.sh" "$lib/PySide6/Qt/lib" "$share/licenses"
cp -r "$root/buildwatch" "$lib/"
find "$lib" -name __pycache__ -prune -exec rm -rf {} +
# ostree setzt alle Zeitstempel zurück, daher Bytecode ohne Zeitprüfung
"$py" -m compileall -q -j0 --invalidation-mode unchecked-hash -s "$t/files" -p /app "$lib"
install -Dm755 "$here/buildwatch.sh" "$t/files/bin/buildwatch"
install -Dm644 "$here/$id.desktop" "$share/applications/$id.desktop"
install -Dm644 "$here/$id.metainfo.xml" "$share/metainfo/$id.metainfo.xml"
install -Dm644 "$here/$id.xml" "$share/mime/packages/$id.xml"
install -Dm644 "$root/buildwatch/data/icon.svg" "$share/icons/hicolor/scalable/apps/$id.svg"
for s in 64 128 256; do
  install -Dm644 "$root/icons/buildwatch/linux/hicolor/${s}x$s/apps/buildwatch.png" "$share/icons/hicolor/${s}x$s/apps/$id.png"
done
"$here/libredwg.sh" "$root/.libredwg"
install -Dm755 "$root/.libredwg/dwg2dxf" "$t/files/bin/dwg2dxf"
install -Dm644 "$root/.libredwg/COPYING" "$share/licenses/libredwg/COPYING"
echo "GNU LibreDWG 0.13.3, unverändert. Quelltext: https://github.com/LibreDWG/libredwg/releases/download/0.13.3/libredwg-0.13.3.tar.xz" > "$share/licenses/libredwg/QUELLE"
mkdir -p "$t/export/share"
# Exec bleibt wie es ist: den Aufruf über "flatpak run" setzt Flatpak beim Installieren ein
cp -r "$share/applications" "$share/icons" "$share/mime" "$share/metainfo" "$t/export/share/"
cp "$here/metadata" "$t/metadata"
flatpak build-export --arch=x86_64 "$b/repo" "$t" stable
flatpak build-bundle --arch=x86_64 --runtime-repo=https://dl.flathub.org/repo/flathub.flatpakrepo \
  "$b/repo" "$root/BuildWatch.flatpak" "$id" stable
ls -lh "$root/BuildWatch.flatpak"
