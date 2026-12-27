#!/bin/bash
# Installiert BuildWatch-Vor-Ort.apk in einem Emulator (braucht KVM) und bedient sie. Ergebnisse in pruefung/.
set -euo pipefail
cd "$(dirname "$0")/../.."
export PATH="$ANDROID_HOME/platform-tools:$ANDROID_HOME/emulator:$ANDROID_HOME/cmdline-tools/latest/bin:$PATH"
[ -w /dev/kvm ] || sudo chmod 666 /dev/kvm
mkdir -p pruefung
echo no | avdmanager create avd -f -n vorort -k "system-images;android-35;google_apis;x86_64" -d pixel_6 >/dev/null
emulator -avd vorort -no-window -no-audio -no-snapshot -no-boot-anim -gpu swiftshader_indirect >pruefung/emulator.txt 2>&1 &
trap 'adb logcat -d >pruefung/logcat.txt || true; adb emu kill || true' EXIT
timeout 300 adb wait-for-device shell 'while [ "$(getprop sys.boot_completed)" != 1 ]; do sleep 2; done'
adb root >/dev/null; sleep 3; adb wait-for-device
adb install -r BuildWatch-Vor-Ort.apk
node app/android/pruefen.mjs
python - <<'P'
from pathlib import Path
from buildwatch import store
p = store.load(next(Path("pruefung").glob("*.buildwatch")))
s = p.sheets[0]
assert [n.text for n in s.notes] == ["Vor Ort"] and s.zones and s.devices[0].name == "K01", p
print("::notice::Weitergegebene Datei öffnet im Programm, Notiz, Zone und Kamera stimmen")
P
