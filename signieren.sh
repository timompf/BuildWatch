#!/bin/bash
# Signiert Veröffentlichungen für das Update im Programm. Läuft nur auf Timons Rechner, nie bei GitHub:
# Selbst wer das GitHub-Konto übernimmt, kann BuildWatch damit kein Update unterschieben.
#   ./signieren.sh schluessel    legt einmalig den Schlüssel an und zeigt den öffentlichen Teil
#   ./signieren.sh 1.5.0         signiert die Prüfsummen dieser Veröffentlichung
set -euo pipefail
key=${BUILDWATCH_SCHLUESSEL:-$HOME/.config/buildwatch-signatur/schluessel.pem}
repo=https://github.com/timompf/BuildWatch
case ${1:-} in
  schluessel)
    [ ! -e "$key" ] || { echo "Es gibt schon einen Schlüssel: $key"; exit 1; }
    mkdir -p "$(dirname "$key")"; chmod 700 "$(dirname "$key")"
    echo "Kennwort für den Schlüssel wählen. Ohne Kennwort und Datei lassen sich keine Updates mehr signieren."
    (umask 077; openssl genpkey -algorithm ed25519 -aes256 -out "$key.neu"); mv "$key.neu" "$key"
    echo "Geheim, bitte getrennt sichern: $key"
    echo "Öffentlich, gehört in KEYS in buildwatch/updates.py:"
    openssl pkey -in "$key" -pubout -outform DER | tail -c 32 | base64;;
  [0-9]*)
    [[ $1 =~ ^[0-9]+(\.[0-9]+){1,3}$ ]] || { echo "Keine Versionsnummer: $1"; exit 1; }
    d=$(mktemp -d); trap 'rm -rf "$d"' EXIT
    curl -fsSL --proto '=https' -o "$d/SHA256SUMS" "$repo/releases/download/v$1/SHA256SUMS"
    for f in "BuildWatch-$1.msi" "BuildWatch-$1.flatpak"; do
      grep -qE "^[0-9a-f]{64} [ *]${f//./\\.}\$" "$d/SHA256SUMS" || { echo "$f fehlt in der Liste"; exit 1; }
    done
    cat "$d/SHA256SUMS"
    echo "Nur signieren, wenn du diese Veröffentlichung selbst beauftragt hast: $repo/releases/tag/v$1"
    read -rp "Signieren? (ja/nein) " a; [ "$a" = ja ] || exit 1
    openssl pkeyutl -sign -rawin -inkey "$key" -in "$d/SHA256SUMS" -out "$d/roh"
    base64 -w0 "$d/roh" > SHA256SUMS.sig
    if command -v gh >/dev/null && gh release upload "v$1" SHA256SUMS.sig --repo timompf/BuildWatch --clobber; then
      echo "Hochgeladen. BuildWatch bietet $1 jetzt an."
    else
      echo "Die Datei $PWD/SHA256SUMS.sig hier zu den Dateien der Veröffentlichung legen: $repo/releases/edit/v$1"
    fi;;
  *) sed -n '4,5s/^# *//p' "$0"; exit 1;;
esac
