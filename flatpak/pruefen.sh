#!/bin/bash
# Prüft das installierte Paket in der echten Laufzeit: Sind alle Bibliotheken da, lassen sich alle Module laden?
# Tests im Quellcode sehen fehlende Bibliotheken nicht, weil das Bausystem sie mitbringt.
set -euo pipefail
flatpak run --command=bash "${1:-io.github.timompf.BuildWatch}" -c '
bad=$(find /app -name "*.so*" -type f | while read -r f; do ldd "$f" 2>/dev/null | grep "not found" | sed "s|^|$f |"; done | sort -u)
[ -z "$bad" ] || { echo "Fehlende Bibliotheken:"; echo "$bad"; exit 1; }
export PYTHONPATH=/app/lib/buildwatch QT_QPA_PLATFORM=offscreen
exec python3 -P -s -c "
import importlib, pkgutil, buildwatch
n = 0
for m in pkgutil.walk_packages(buildwatch.__path__, \"buildwatch.\"):
    if not m.name.endswith(\"__main__\"):
        importlib.import_module(m.name); n += 1
from PySide6.QtNetwork import QSslSocket
assert QSslSocket.supportsSsl(), \"keine verschlüsselte Verbindung\"
print(n, \"Module geladen, Bibliotheken vollständig, TLS:\", QSslSocket.sslLibraryVersionString())
"'
