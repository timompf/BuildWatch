#!/bin/bash
# Signiert Veröffentlichungen für das Update im Programm. Das macht sonst der Ablauf „Release“ mit einem eigenen Schlüssel.
# Timons Schlüssel bleibt auf seinem Rechner, als Reserve: für den Wechsel und falls der bei GitHub verloren geht.
#   ./signieren.sh github        legt einen neuen Schlüssel für GitHub an, hinterlegt ihn dort und zeigt den öffentlichen Teil
#   ./signieren.sh flatpak       richtet einmalig die Quelle für Updates des Flatpaks ein: eigener GPG-Schlüssel bei GitHub und GitHub Pages
#   ./signieren.sh 1.5.0         signiert die Prüfsummen dieser Veröffentlichung mit Timons Schlüssel
#   ./signieren.sh schluessel    legt einmalig Timons Schlüssel an und zeigt den öffentlichen Teil
# Nur im Ablauf „Release“: ./signieren.sh liste SHA256SUMS, mit dem Schlüssel in der Variablen SIGNATUR
set -euo pipefail
key=${BUILDWATCH_SCHLUESSEL:-$HOME/.config/buildwatch-signatur/schluessel.pem}
repo=https://github.com/timompf/BuildWatch
oeffentlich() { openssl pkey -in "$1" -pubout -outform DER | tail -c 32 | base64; }
unterschreiben() { openssl pkeyutl -sign -rawin -inkey "$1" -in "$2" -out "$d/roh"; base64 -w0 "$d/roh" > SHA256SUMS.sig; }
umgebung() { # „signatur“: Nur Abläufe auf main kommen an die Schlüssel, andere Branches nicht
  gh api -X PUT "$e" --input - >/dev/null <<< '{"deployment_branch_policy":{"protected_branches":false,"custom_branch_policies":true}}'
  [ "$(gh api "$e/deployment-branch-policies" --jq '[.branch_policies[].name] | join(" ")')" = main ] ||
    gh api -X POST "$e/deployment-branch-policies" -f name=main >/dev/null
}
r=${repo#https://github.com/}; e=repos/$r/environments/signatur
case ${1:-} in
  schluessel)
    [ ! -e "$key" ] || { echo "Es gibt schon einen Schlüssel: $key"; exit 1; }
    mkdir -p "$(dirname "$key")"; chmod 700 "$(dirname "$key")"
    echo "Kennwort für den Schlüssel wählen. Ohne Kennwort und Datei lassen sich keine Updates mehr signieren."
    (umask 077; openssl genpkey -algorithm ed25519 -aes256 -out "$key.neu"); mv "$key.neu" "$key"
    echo "Geheim, bitte getrennt sichern: $key"
    echo "Öffentlich, gehört in KEYS in buildwatch/updates.py:"
    oeffentlich "$key";;
  github)
    d=$(mktemp -d); trap 'rm -rf "$d"' EXIT
    (umask 077; openssl genpkey -algorithm ed25519 -out "$d/neu")
    if command -v gh >/dev/null && gh auth status >/dev/null 2>&1; then
      umgebung
      gh secret set SIGNATUR --env signatur --repo "$r" < "$d/neu"
      echo "Der geheime Teil liegt jetzt bei GitHub und sonst nirgends."
    else
      echo "Ohne angemeldetes „gh“ von Hand: $repo/settings/environments"
      echo "1. „New environment“, Name: signatur"
      echo "2. „Deployment branches and tags“: „Selected branches and tags“, Regel: main"
      echo "3. „Add environment secret“, Name: SIGNATUR, Wert ist alles von BEGIN bis END. Nirgends sonst speichern oder verschicken:"
      cat "$d/neu"
    fi
    echo "Öffentlich, gehört zusätzlich in KEYS in buildwatch/updates.py:"
    oeffentlich "$d/neu";;
  flatpak)
    [ ! -e "$(dirname "$0")/buildwatch/data/flatpak.asc" ] || { echo "Die Quelle gibt es schon. Mit einem neuen Schlüssel nähmen vorhandene Installationen keine Updates mehr an."; exit 1; }
    command -v gpg >/dev/null || { echo "gpg fehlt"; exit 1; }
    d=$(mktemp -d); export GNUPGHOME=$d/gpg; mkdir -m700 "$GNUPGHOME"
    trap 'gpgconf --kill gpg-agent || true; rm -rf "$d"' EXIT
    gpg --batch -q --passphrase '' --quick-gen-key "BuildWatch Flatpak" ed25519 sign never
    (umask 077; gpg --batch --armor --export-secret-keys > "$d/neu")
    if command -v gh >/dev/null && gh auth status >/dev/null 2>&1; then
      umgebung
      gh secret set FLATPAK_GPG --env signatur --repo "$r" < "$d/neu"
      gh api "repos/$r/pages" >/dev/null 2>&1 || gh api -X POST "repos/$r/pages" -f build_type=workflow >/dev/null
      echo "Der geheime Teil liegt jetzt bei GitHub und sonst nirgends. GitHub Pages ist an."
    else
      echo "Ohne angemeldetes „gh“ von Hand:"
      echo "1. $repo/settings/pages: unter „Source“ „GitHub Actions“ wählen"
      echo "2. $repo/settings/environments, „signatur“, „Add environment secret“, Name: FLATPAK_GPG"
      echo "   Wert ist alles von BEGIN bis END. Nirgends sonst speichern oder verschicken:"
      cat "$d/neu"
    fi
    echo "Öffentlich, gehört nach buildwatch/data/flatpak.asc:"
    gpg --batch --armor --export;;
  liste)
    d=$(mktemp -d); trap 'rm -rf "$d"' EXIT
    (umask 077; printf '%s\n' "$SIGNATUR" > "$d/key")
    grep -qF "\"$(oeffentlich "$d/key")\"" "$(dirname "$0")/buildwatch/updates.py" || { echo "Der Schlüssel bei GitHub steht nicht in KEYS, BuildWatch lehnte ihn ab"; exit 1; }
    unterschreiben "$d/key" "$2";;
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
    unterschreiben "$key" "$d/SHA256SUMS"
    if command -v gh >/dev/null && gh release upload "v$1" SHA256SUMS.sig --repo timompf/BuildWatch --clobber; then
      echo "Hochgeladen. BuildWatch bietet $1 jetzt an."
    else
      echo "Die Datei $PWD/SHA256SUMS.sig hier zu den Dateien der Veröffentlichung legen: $repo/releases/edit/v$1"
    fi;;
  *) sed -n '4,7s/^# *//p' "$0"; exit 1;;
esac
