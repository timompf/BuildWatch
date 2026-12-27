#!/bin/bash
# Legt die Kerberos-Bibliotheken nach $1. Qt Network ist dagegen gebunden, die Laufzeit 25.08 enthält sie nicht.
# Ohne sie öffnet sich die Karte nicht. Lizenztexte landen in $2.
set -euo pipefail
lib=$1; lic=$2; base=https://conda.anaconda.org/conda-forge/linux-64
tmp=$(mktemp -d); trap 'rm -rf "$tmp"' EXIT
get() {  # Paket, Prüfsumme
  curl -fsSL -o "$tmp/$1.conda" "$base/$1.conda"
  echo "$2  $tmp/$1.conda" | sha256sum -c -
  mkdir "$tmp/$1"; unzip -q "$tmp/$1.conda" -d "$tmp/$1"
  for part in pkg info; do zstd -dc "$tmp/$1/$part-$1.tar.zst" | tar -x -C "$tmp/$1"; done
  mkdir -p "$lic/${1%%-*}"; cp -r "$tmp/$1/info/licenses/." "$lic/${1%%-*}/"
  echo "Unverändert übernommen: $base/$1.conda" > "$lic/${1%%-*}/QUELLE"
}
k=krb5-1.22.5-h60a1d8a_1; u=keyutils-1.6.3-hebe6cf0_2
get $k 88d3bdc12db7b95dfd5eff2cbe100b46e570633c222b6223e377320c62422a6d
get $u 924dd82710e33c07decb8e767a6ff6c2aaad812c350c8b933def7d90dc5d3e36
for n in libgssapi_krb5.so.2 libkrb5.so.3 libk5crypto.so.3 libkrb5support.so.0 libcom_err.so.3; do
  cp -L "$tmp/$k/lib/$n" "$lib/"
done
cp -L "$tmp/$u/lib/libkeyutils.so.1" "$lib/"
