#!/bin/bash
# Baut BuildWatch-Vor-Ort.apk ohne Gradle.
# Braucht JDK 17+, Android SDK (ANDROID_HOME) mit build-tools 35.0.1 und platforms/android-35.
# Signatur: SCHLUESSEL=<Datei.p12> SCHLUESSEL_KENNWORT=<Datei mit Kennwort>. Ohne Angabe entsteht ein Testschlüssel,
# damit signierte Pakete lassen sich nicht über ein richtig signiertes installieren.
# Nur für pruefen.sh: PROBE_QUELLE=<http-Adresse im Emulator> statt GitHub, PROBE_VERSION=<Version>. Geht nur mit Testschlüssel.
set -euo pipefail
cd "$(dirname "$0")"
sdk=${ANDROID_HOME:?ANDROID_HOME fehlt}; bt=$sdk/build-tools/35.0.1; jar=$sdk/platforms/android-35/android.jar
name=${PROBE_VERSION:-$(cat ../VERSION)}; IFS=. read -r a b c <<<"$name"
rm -rf build; mkdir -p build/{web/schrift,gen,klassen,dex}
cp ../web/* build/web/
cp ../../buildwatch/data/Barlow-{Medium,SemiBold}.ttf ../../buildwatch/data/Barlow-OFL.txt build/web/schrift/
cp -r res build/res
liste=https://api.github.com/repos/timompf/BuildWatch/releases/latest pakete=https://github.com/timompf/BuildWatch/releases/download/
if [ -n "${PROBE_QUELLE:-}" ]; then
  liste=$PROBE_QUELLE/liste pakete=$PROBE_QUELLE/
  sed -i 's/cleartextTrafficPermitted="false"/cleartextTrafficPermitted="true"/' build/res/xml/netz.xml
fi
echo "package io.github.timompf.buildwatch.vorort; final class Quelle { static final String LISTE = \"$liste\", PAKETE = \"$pakete\"; }" >build/gen/Quelle.java
"$bt/aapt2" compile --dir build/res -o build/res.zip
"$bt/aapt2" link -o build/roh.apk -I "$jar" --manifest AndroidManifest.xml --java build/gen -A build/web --auto-add-overlay \
  --min-sdk-version 29 --target-sdk-version 35 --version-code $((a * 10000 + b * 100 + c)) --version-name "$name" build/res.zip
javac -nowarn -Xlint:-options --release 11 -cp "$jar" -d build/klassen $(find src build/gen -name '*.java')
"$bt/d8" --release --min-api 29 --lib "$jar" --output build/dex $(find build/klassen -name '*.class')
(cd build/dex && zip -q ../roh.apk classes.dex)
"$bt/zipalign" -f 4 build/roh.apk build/gerade.apk
if [ -z "${SCHLUESSEL:-}" ]; then
  SCHLUESSEL=build/test.p12; SCHLUESSEL_KENNWORT=build/kennwort; echo testtest >build/kennwort
  keytool -genkeypair -keystore $SCHLUESSEL -storetype PKCS12 -storepass:file $SCHLUESSEL_KENNWORT -alias buildwatch -keyalg RSA -keysize 2048 -validity 9999 -dname CN=Test 2>/dev/null
fi
"$bt/apksigner" sign --ks "$SCHLUESSEL" --ks-pass "file:$SCHLUESSEL_KENNWORT" --out ../../BuildWatch-Vor-Ort.apk build/gerade.apk
rm -f ../../BuildWatch-Vor-Ort.apk.idsig
zert=$("$bt/apksigner" verify --print-certs ../../BuildWatch-Vor-Ort.apk)
if [ -n "${PROBE_QUELLE:-}${PROBE_VERSION:-}" ] && ! grep -q "certificate DN: CN=Test$" <<<"$zert"; then
  rm ../../BuildWatch-Vor-Ort.apk; echo "Probefassungen nur mit Testschlüssel"; exit 1
fi
grep SHA-256 <<<"$zert"
