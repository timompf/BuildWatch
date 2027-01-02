#!/bin/bash
# Installiert BuildWatch-Vor-Ort.apk in einem Emulator (braucht KVM) und bedient sie. Ergebnisse in pruefung/.
set -euo pipefail
cd "$(dirname "$0")/../.."
export PATH="$ANDROID_HOME/platform-tools:$ANDROID_HOME/emulator:$ANDROID_HOME/cmdline-tools/latest/bin:$PATH"
# Für das Update: diese Fassung mit Testserver statt GitHub, dazu eine neuere mit demselben und eine mit fremdem Schlüssel
t=$(mktemp -d); mkdir -p "$t/v99.0.0"; cp app/android/build/{test.p12,kennwort} "$t/"; mv BuildWatch-Vor-Ort.apk "$t/echt.apk"
export SCHLUESSEL=$t/test.p12 SCHLUESSEL_KENNWORT=$t/kennwort
PROBE_QUELLE=http://10.0.2.2:8770 app/android/build.sh; mv BuildWatch-Vor-Ort.apk "$t/probe.apk"
PROBE_VERSION=99.0.0 app/android/build.sh; mv BuildWatch-Vor-Ort.apk "$t/neu.apk"
SCHLUESSEL='' PROBE_VERSION=99.0.0 app/android/build.sh; mv BuildWatch-Vor-Ort.apk "$t/fremd.apk"
mv "$t/echt.apk" BuildWatch-Vor-Ort.apk; export UPDATE=$t
[ -w /dev/kvm ] || sudo chmod 666 /dev/kvm
# Ohne feste Ablage legt avdmanager das Gerät unter ~/.config an und der Emulator sucht es unter ~/.android
export ANDROID_AVD_HOME=$PWD/app/android/build/avd
mkdir -p pruefung "$ANDROID_AVD_HOME"
echo no | avdmanager create avd -f -n vorort -k "system-images;android-35;google_apis;x86_64" -d pixel_6 >/dev/null
emulator -avd vorort -no-window -no-audio -no-snapshot -no-boot-anim -dns-server 8.8.8.8,1.1.1.1 -gpu swiftshader_indirect >pruefung/emulator.txt 2>&1 &
trap 'tail -5 pruefung/emulator.txt; timeout 20 adb logcat -d >pruefung/logcat.txt || true; timeout 20 adb emu kill || true' EXIT
sleep 5; kill -0 $! # Emulator läuft
timeout 300 adb wait-for-device shell 'while [ "$(getprop sys.boot_completed)" != 1 ]; do sleep 2; done'
for n in 1 2 3 4 5; do adb root >/dev/null && break; sleep 4; done; sleep 3; # direkt nach dem Start ist die Verbindung manchmal noch zu
 adb wait-for-device
adb install -r BuildWatch-Vor-Ort.apk
timeout 600 node app/android/pruefen.mjs
python - <<'P'
from pathlib import Path
from buildwatch import store, trees
p = store.load(next(Path("pruefung").glob("*.buildwatch")))
s = p.sheets[0]
assert [n.text for n in s.notes] == ["Vor Ort"] and s.zones and [d.name for d in s.devices] == ["K01", "L01"], p
assert [o.kind for o in s.obstacles] == ["tree"] and abs(trees.radius(s.obstacles[0]) * s.m_per_px - 2.75) < 0.01, s.obstacles
print("::notice::Weitergegebene Datei öffnet im Programm, Notiz, Zone, Baum, Leuchte und Kamera stimmen")
P
