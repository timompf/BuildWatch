#!/bin/bash
# Baut BuildWatch.msi unter Linux. Braucht Python 3.13 mit pip und pefile (PYTHON=...), curl, unzip,
# gcc-mingw-w64-x86-64, wixl und ImageMagick.
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd); root=$(dirname "$here"); py=${PYTHON:-python3.13}
host=x86_64-w64-mingw32; pyver=3.13.17; pysum=dce409744b088f94c6e37ba41f8100c384c27e029e843237364c602d30d475e5
b=$root/build-win; t=$b/BuildWatch; cache=$root/.cache-win
version=$(sed -n 's/^__version__ = "\(.*\)"/\1/p' "$root/buildwatch/__init__.py")
rm -rf "$b"; mkdir -p "$t/app" "$cache"
"$root/flatpak/libredwg.sh" "$root/.libredwg-win" $host &
dwg=$!
[ -f "$cache/python.zip" ] || curl -fsSL -o "$cache/python.zip" "https://api.nuget.org/v3-flatcontainer/python/$pyver/python.$pyver.nupkg"
echo "$pysum  $cache/python.zip" | sha256sum -c -
unzip -q "$cache/python.zip" 'tools/*' -d "$b/py"
cp -r "$b/py/tools/Lib" "$b/py/tools/DLLs" "$b/py/tools/LICENSE.txt" "$b/py/tools"/{python3,python313,vcruntime140,vcruntime140_1}.dll "$t/"
mv "$t/LICENSE.txt" "$t/LICENSE-Python.txt"
rm -f "$t/DLLs/python.cat"
"$py" -m pip install -q --no-compile --only-binary=:all: --python-version 3.13 --platform win_amd64 \
  --target "$t/app" -r "$root/flatpak/requirements.txt"
"$py" "$here/pakete.py" prune "$t"
cp "$t/app/PySide6"/msvcp140*.dll "$t/"
cp -r "$root/buildwatch" "$t/app/"
printf 'Lib\r\nDLLs\r\napp\r\n' > "$t/python313._pth"
find "$t" -name __pycache__ -prune -exec rm -rf {} +
"$py" -m compileall -q -j0 --invalidation-mode unchecked-hash -s "$t" "$t/Lib" "$t/app"
i=$root/icons/buildwatch/linux/hicolor
convert $(for s in 16 24 32 48 64 128 256; do echo "$i/${s}x$s/apps/buildwatch.png"; done) "$b/buildwatch.ico"
$host-windres -I "$b" -I "$here" -DVER_COMMA="${version//./,},0" -DVER_TEXT="\\\"$version\\\"" "$here/launcher.rc" -O coff -o "$b/launcher.o"
$host-gcc -O2 -s -Wall -municode -mwindows -static-libgcc -Wl,--no-insert-timestamp -o "$t/BuildWatch.exe" "$here/launcher.c" "$b/launcher.o" "$t/python313.dll"
wait $dwg
mkdir "$t/dwg2dxf"
cp "$root/.libredwg-win/dwg2dxf.exe" "$root/.libredwg-win/COPYING" "$t/dwg2dxf/"
echo "GNU LibreDWG 0.13.3, unverändert. Quelltext: https://github.com/LibreDWG/libredwg/releases/download/0.13.3/libredwg-0.13.3.tar.xz" > "$t/dwg2dxf/QUELLE.txt"
"$py" "$here/pakete.py" check "$t"
paket() { # VERSION AUSGABE
  "$py" "$here/msi.py" "$t" "$1" "$b/buildwatch.wxs"
  wixl -a x64 -o "$2" "$b/buildwatch.wxs"
  # wixl trägt immer Englisch ein
  msibuild "$2" -s "BuildWatch $1" timompf "x64;1031"
}
paket "$version" "$root/BuildWatch.msi"
# Derselbe Inhalt unter höherer Nummer: damit prüft pruefen.ps1 das Update. Nie veröffentlichen.
[ -z "${PRUEFPAKET:-}" ] || paket 99.0.0 "$root/$PRUEFPAKET"
ls -lh "$root/BuildWatch.msi"
