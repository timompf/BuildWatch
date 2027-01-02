#!/bin/bash
# Signiert das fertige Flatpak mit GPG und baut daraus die Quelle, aus der sich installierte Flatpaks aktualisieren.
#   FLATPAK_GPG=<geheimer Schlüssel> flatpak/quelle.sh BuildWatch.flatpak <Ordner der Quelle>
#   FLATPAK_GPG=<geheimer Schlüssel> flatpak/quelle.sh pruefen      prüft nur, ob der Schlüssel zum Programm passt
# Das Paket wird durch die signierte Fassung ersetzt: Flatpak lehnt sonst die Installation über eine eingerichtete Quelle ab.
# Gegenstück im Programm: SOURCE und SOURCE_KEY in buildwatch/updates.py
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd); key=$here/../buildwatch/data/flatpak.asc; id=io.github.timompf.BuildWatch
paket=$1; ziel=${2:-}
[ -n "${FLATPAK_GPG:-}" ] || { echo "Kein Schlüssel in FLATPAK_GPG, siehe ./signieren.sh flatpak"; exit 1; }
[ "$paket" = pruefen ] || { [ -n "$ziel" ] && [ ! -e "$ziel" ]; } || { echo "Ordner fehlt oder ist schon da: $ziel"; exit 1; }
d=$(mktemp -d); export GNUPGHOME=$d/gpg; mkdir -m700 "$GNUPGHOME"
trap 'gpgconf --kill gpg-agent || true; rm -rf "$d"' EXIT
gpg --batch -q --import <<< "$FLATPAK_GPG"
finger() { awk -F: '/^fpr/{print $10; exit}'; }
k=$(gpg --batch --list-secret-keys --with-colons | finger)
[ -n "$k" ] && [ "$k" = "$(gpg --batch --show-keys --with-colons "$key" | finger)" ] || { echo "Der Schlüssel passt nicht zu buildwatch/data/flatpak.asc"; exit 1; }
[ "$paket" != pruefen ] || { echo "Der Schlüssel passt"; exit 0; }
sign=(--gpg-sign="$k" --gpg-homedir="$GNUPGHOME")
ostree init --mode=archive-z2 --repo="$d/repo"
flatpak build-import-bundle --no-update-summary "$d/repo" "$paket"
flatpak build-sign --arch=x86_64 "${sign[@]}" "$d/repo" "$id" stable
flatpak build-update-repo "${sign[@]}" --title=BuildWatch --default-branch=stable "$d/repo"
flatpak build-bundle --arch=x86_64 --runtime-repo=https://dl.flathub.org/repo/flathub.flatpakrepo "$d/repo" "$d/neu.flatpak" "$id" stable
mkdir -p "$(dirname "$ziel")"; mv "$d/repo" "$ziel"; mv "$d/neu.flatpak" "$paket"
