import base64
import hashlib
import json
import os
import re
import shlex
import shutil
import subprocess
import sys
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import pytest

pytest.importorskip("PySide6.QtNetwork")

from cryptography.hazmat.primitives import serialization  # noqa: E402
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey  # noqa: E402
from PySide6.QtCore import QSettings, QStandardPaths, QUrl  # noqa: E402

from buildwatch import __version__, updates  # noqa: E402
from buildwatch.ui import updatedialog  # noqa: E402
from buildwatch.ui.updatedialog import AUTO, LAST, UpdateDialog, Updater, Updates  # noqa: E402

PACKAGE = b"paket" * 100_000
KEY, FOREIGN = Ed25519PrivateKey.generate(), Ed25519PrivateKey.generate()


def public(key) -> str:
    return base64.b64encode(key.public_key().public_bytes(serialization.Encoding.Raw, serialization.PublicFormat.Raw)).decode()


def answer(version="99.0.0", size=len(PACKAGE), without=()):
    names = {f"BuildWatch-{version}.flatpak": size, f"BuildWatch-{version}.msi": size, "SHA256SUMS": 200, "SHA256SUMS.sig": 88}
    return {"tag_name": f"v{version}", "body": "Kurz.\r\n\r\n## Installieren\r\n\r\n- msi\r\n\r\n## Neu\r\n\r\n- Punkt",
            "assets": [{"name": n, "size": s} for n, s in names.items() if n not in without]}


def sums(version="99.0.0", data=PACKAGE) -> bytes:
    h = hashlib.sha256(data).hexdigest()
    return f"{h}  BuildWatch-{version}.flatpak\n{h}  BuildWatch-{version}.msi\n".encode()


def signature(text: bytes, key=KEY) -> bytes:
    return base64.b64encode(key.sign(text))


@pytest.fixture
def github(monkeypatch):
    """Eigener Server statt GitHub: Pfad auf Antwort."""
    files, asked = {}, []

    class H(BaseHTTPRequestHandler):
        def do_GET(self):
            asked.append(self.path)
            body = files.get(self.path)
            self.send_response(200 if body is not None else 404)
            self.send_header("Content-Length", str(len(body or b"")))
            self.end_headers()
            self.wfile.write(body or b"")

        def log_message(self, *a):
            pass

    s = ThreadingHTTPServer(("127.0.0.1", 0), H)  # Qt hält auch leere Verbindungen offen
    s.block_on_close = False
    threading.Thread(target=s.serve_forever, daemon=True).start()
    base = f"http://127.0.0.1:{s.server_port}"
    monkeypatch.setattr(updates, "KEYS", (public(Ed25519PrivateKey.generate()), public(KEY)))
    monkeypatch.setattr(updates, "REPO", base + "/r")
    monkeypatch.setattr(updates, "LATEST", base + "/latest")

    def put(version="99.0.0", listed=None, key=KEY, **change):
        text = sums(version) if listed is None else listed
        files["/latest"] = json.dumps(answer(version, **change)).encode()
        folder = f"/r/releases/download/v{version}/"
        files.update({folder + "SHA256SUMS": text, folder + "SHA256SUMS.sig": signature(text, key), **{
            folder + f"BuildWatch-{version}{e}": PACKAGE for e in (".flatpak", ".msi")}})
    put.files, put.asked = files, asked
    yield put
    s.shutdown()
    s.server_close()


@pytest.fixture(autouse=True)
def source(monkeypatch, tmp_path):
    """Ohne Update-Quelle. `source()` legt ihren Schlüssel an."""
    key = tmp_path / "quelle.asc"
    monkeypatch.setattr(updates, "SOURCE_KEY", key)
    monkeypatch.setattr(updates, "FLATPAK_REPLACED", tmp_path / "ersetzt")
    return lambda: key.write_bytes(b"oeffentlich")


@pytest.fixture
def updater(qtbot, tmp_path, monkeypatch):
    monkeypatch.setattr(updatedialog, "folder", lambda: tmp_path / "updates")
    monkeypatch.setattr(updates, "kind", lambda: "flatpak")
    QSettings().remove("updates")
    yield Updater()
    QSettings().remove("updates")


@pytest.fixture
def window(qtbot, updater, monkeypatch, tmp_path):
    monkeypatch.setattr(QStandardPaths, "writableLocation", staticmethod(lambda _: str(tmp_path)))
    from buildwatch.ui.window import MainWindow
    w = MainWindow()
    qtbot.addWidget(w)
    w.show()
    return w


def test_vergleich_zaehlt_als_zahl():
    assert updates.newer("1.10.0", "1.9.9") and updates.newer("v1.5", "1.4.9")
    assert not updates.newer("1.4.0", "1.4") and not updates.newer("1.3.9", "1.4.0")
    with pytest.raises(ValueError):
        updates.numbers("app-1.0.0")


def test_paket_passt_zum_rechner():
    r = updates.parse(answer(), "flatpak")
    assert r.name == "BuildWatch-99.0.0.flatpak" and r.size == len(PACKAGE) and r.signed and not r.sha256
    assert updates.parse(answer(), "windows").name == "BuildWatch-99.0.0.msi"
    assert not updates.parse(answer(), "").name
    assert not updates.parse(answer(size=2 << 30), "flatpak").name
    assert not updates.parse(answer(without=["SHA256SUMS.sig"]), "flatpak").signed


def test_nur_mit_gueltiger_signatur():
    r = updates.parse(answer(), "flatpak")
    text = sums()
    good = signature(text)
    assert updates.verified(r, text, good, [public(KEY)]).sha256 == hashlib.sha256(PACKAGE).hexdigest()
    for why, args in {"fremder Schlüssel": (text, signature(text, FOREIGN)), "geänderte Liste": (text + b" ", good), "keine": (text, b""),
                      "kein Base64": (text, b"%%%"), "gekürzt": (text, good[:-4])}.items():
        with pytest.raises(ValueError):
            updates.verified(r, *args, [public(KEY)])
            pytest.fail(why)
    with pytest.raises(ValueError):  # ohne hinterlegten Schlüssel gilt nichts
        updates.verified(r, text, good, [])


def test_hinterlegte_schluessel_sind_gueltig():
    assert updates.KEYS
    for k in updates.KEYS:
        assert len(base64.b64decode(k, validate=True)) == 32
    with pytest.raises(ValueError):  # der Testschlüssel gilt im echten Programm nicht
        updates.verified(updates.parse(answer(), "flatpak"), sums(), signature(sums()))


def test_alte_echte_liste_gilt_nicht_unter_neuer_nummer():
    old = sums("1.0.0")
    with pytest.raises(ValueError):
        updates.verified(updates.parse(answer(), "flatpak"), old, signature(old), [public(KEY)])


@pytest.mark.parametrize("data", [{}, [], {"tag_name": None}, {"tag_name": "v1.0.0"}, {"tag_name": "neu", "assets": []}])
def test_unerwartete_antwort(data):
    with pytest.raises(ValueError):
        updates.parse(data, "flatpak")


def test_flatpak_behaelt_den_ort_der_installation():
    assert updates.scope("[Instance]\napp-path=/var/lib/flatpak/app/x/files\n") == "--system"
    assert updates.scope("[Instance]\napp-path=/home/a/.local/share/flatpak/app/x/files\n") == "--user"


def test_flatpak_bleibt_in_der_sandbox():
    meta = (Path(__file__).parents[1] / "flatpak" / "metadata").read_text("utf-8")
    assert "org.freedesktop.Flatpak" not in meta


def test_adresse_der_quelle_nur_zusammen_mit_dem_schluessel(tmp_path, source):
    """Stünde sie im Paket, holte eine ältere Installation Updates, ohne deren Signatur zu prüfen."""
    for f in (Path(__file__).parents[1] / "flatpak").glob("*.sh"):
        assert "--repo-url" not in f.read_text("utf-8")
    file = tmp_path / "BuildWatch-99.0.0.flatpak"
    assert updates.SOURCE not in updates.flatpak_command(file)
    source()
    line = updates.flatpak_command(file)
    first, second = line.split(" && ")
    assert shlex.split(first) == ["flatpak", "install", "--user", str(file)] and f"--url={updates.SOURCE}" in second and " --gpg-verify " in second
    assert (tmp_path / "flatpak.asc").read_bytes() == b"oeffentlich" and f"--gpg-import={tmp_path / 'flatpak.asc'}" in second


@pytest.mark.skipif(sys.platform == "win32" or not shutil.which("gpg"), reason="braucht gpg")
def test_quelle_einrichten(tmp_path):
    """Ohne gh nennt signieren.sh beide Schlüssel. quelle.sh nimmt nur den, dessen Gegenstück im Programm steht."""
    root = Path(__file__).parents[1]
    (tmp_path / "bin").mkdir()
    (tmp_path / "bin" / "gh").write_text("#!/bin/bash\nexit 1\n")
    (tmp_path / "bin" / "gh").chmod(0o755)
    for d in ("buildwatch/data", "flatpak"):
        (tmp_path / d).mkdir(parents=True)
    tool, build = shutil.copy(root / "signieren.sh", tmp_path), shutil.copy(root / "flatpak" / "quelle.sh", tmp_path / "flatpak")
    env = dict(os.environ, PATH=f"{tmp_path / 'bin'}:{os.environ['PATH']}")
    make = lambda: subprocess.run([tool, "flatpak"], env=env, capture_output=True, text=True)  # noqa: E731
    block = lambda text, kind: re.search(rf"-----BEGIN PGP {kind} KEY BLOCK-----.*?-----END PGP {kind} KEY BLOCK-----", text, re.S)[0]  # noqa: E731
    one, two = make().stdout, make().stdout
    (tmp_path / "buildwatch/data/flatpak.asc").write_text(block(one, "PUBLIC"))
    assert "PRIVATE" not in block(one, "PUBLIC") and make().returncode  # ein zweiter Schlüssel sperrte vorhandene Installationen aus
    (tmp_path / "bin" / "ostree").write_text("#!/bin/bash\necho weiter; exit 7\n")
    (tmp_path / "bin" / "ostree").chmod(0o755)
    for text, want in ((one, "weiter"), (two, "passt nicht")):
        r = subprocess.run([build, "x.flatpak", "ziel"], env=dict(env, FLATPAK_GPG=block(text, "PRIVATE")), cwd=tmp_path, capture_output=True, text=True)
        assert r.returncode and want in r.stdout, r.stderr
        r = subprocess.run([build, "pruefen"], env=dict(env, FLATPAK_GPG=block(text, "PRIVATE")), capture_output=True, text=True)
        assert (r.returncode == 0) == (text is one), r.stdout


def test_schluessel_der_quelle_ist_nur_der_oeffentliche_teil():
    text = (Path(updates.__file__).parent / "data" / "flatpak.asc").read_text("utf-8")
    assert text.startswith("-----BEGIN PGP PUBLIC KEY BLOCK-----") and "PRIVATE" not in text


@pytest.mark.skipif(sys.platform == "win32" or not shutil.which("openssl"), reason="braucht openssl")
def test_signieren_passt_zum_programm(tmp_path):
    """Dieselben Aufrufe wie in signieren.sh, dort fragt openssl zusätzlich nach dem Kennwort."""
    tool = Path(__file__).parents[1] / "signieren.sh"
    key = tmp_path / "k" / "s.pem"
    (tmp_path / "bin").mkdir()
    real = shutil.which("openssl")
    (tmp_path / "bin" / "openssl").write_text(f'#!/bin/bash\na=()\nfor x; do [ "$x" = -aes256 ] || a+=("$x"); done\nexec {real} "${{a[@]}}"\n')
    (tmp_path / "bin" / "curl").write_text(f'#!/bin/bash\nwhile [ "$1" != -o ]; do shift; done\ncp "{tmp_path}/liste" "$2"\n')
    (tmp_path / "bin" / "gh").write_text("#!/bin/bash\nexit 1\n")
    for f in (tmp_path / "bin").iterdir():
        f.chmod(0o755)
    (tmp_path / "liste").write_bytes(sums())
    env = dict(os.environ, BUILDWATCH_SCHLUESSEL=str(key), PATH=f"{tmp_path / 'bin'}:{os.environ['PATH']}")
    out = subprocess.run([tool, "schluessel"], env=env, check=True, capture_output=True, text=True).stdout
    assert key.stat().st_mode & 0o077 == 0
    subprocess.run([tool, "99.0.0"], env=env, check=True, input="ja\n", text=True, cwd=tmp_path, stdout=subprocess.DEVNULL)
    r = updates.verified(updates.parse(answer(), "flatpak"), sums(), (tmp_path / "SHA256SUMS.sig").read_bytes(), [out.split()[-1]])
    assert r.sha256


@pytest.mark.skipif(sys.platform == "win32" or not shutil.which("openssl"), reason="braucht openssl")
def test_signieren_im_ablauf(tmp_path):
    """Der Ablauf „Release“ signiert nur mit einem Schlüssel, den das Programm kennt."""
    (tmp_path / "bin").mkdir()
    (tmp_path / "bin" / "gh").write_text("#!/bin/bash\nexit 1\n")
    (tmp_path / "bin" / "gh").chmod(0o755)
    (tmp_path / "buildwatch").mkdir()
    tool = shutil.copy(Path(__file__).parents[1] / "signieren.sh", tmp_path)
    env = dict(os.environ, PATH=f"{tmp_path / 'bin'}:{os.environ['PATH']}")
    out = subprocess.run([tool, "github"], env=env, check=True, capture_output=True, text=True).stdout
    env["SIGNATUR"] = out[out.index("-----BEGIN"):out.index("Öffentlich")].strip()
    (tmp_path / "SHA256SUMS").write_bytes(sums())
    run = lambda: subprocess.run([tool, "liste", "SHA256SUMS"], env=env, cwd=tmp_path, capture_output=True).returncode  # noqa: E731
    (tmp_path / "buildwatch" / "updates.py").write_text('KEYS = ("fremd",)')
    assert run() and not (tmp_path / "SHA256SUMS.sig").exists()
    (tmp_path / "buildwatch" / "updates.py").write_text(f'KEYS = ("{out.split()[-1]}",)')
    assert not run()
    assert updates.verified(updates.parse(answer(), "flatpak"), sums(), (tmp_path / "SHA256SUMS.sig").read_bytes(), [out.split()[-1]]).sha256


def test_suche_und_laden(qtbot, github, updater):
    github()
    with qtbot.waitSignal(updater.found) as s:
        updater.check()
    assert QSettings().value(LAST, 0, int)
    with qtbot.waitSignal(updater.loaded) as got:
        updater.download(s.args[0])
    assert got.args[0].name == "BuildWatch-99.0.0.flatpak" and got.args[0].read_bytes() == PACKAGE


def test_aktuell_und_nicht_erreichbar(qtbot, github, updater):
    github(version=__version__)
    with qtbot.waitSignal(updater.current):
        updater.check()
    QSettings().remove(LAST)
    for body in (None, b"<html>", b"[]"):
        github.files["/latest"] = body
        with qtbot.waitSignal(updater.failed):
            updater.check()
    assert not QSettings().value(LAST, 0, int)  # beim nächsten Start noch einmal


def test_unsigniert_oder_falsch_signiert_wird_nicht_angeboten(qtbot, github, updater):
    found = []
    updater.found.connect(found.append)
    for change, text in (({"without": ["SHA256SUMS.sig"]}, "noch nicht signiert"), ({"key": FOREIGN}, "Signatur ungültig"),
                         ({"listed": sums("1.0.0")}, "fehlt in der signierten Liste")):
        github(**change)
        with qtbot.waitSignal(updater.failed) as why:
            updater.check()
        assert text in why.args[0]
    assert not found and not QSettings().value(LAST, 0, int)


@pytest.mark.parametrize("change", [{"listed": sums(data=b"anderes")}, {"size": len(PACKAGE) - 1}, {"size": len(PACKAGE) + 1}])
def test_falsche_datei_wird_verworfen(qtbot, github, updater, tmp_path, change):
    github(**change)
    with qtbot.waitSignal(updater.found) as s:
        updater.check()
    with qtbot.waitSignal(updater.failed) as why:
        updater.download(s.args[0])
    assert "verworfen" in why.args[0] and not list((tmp_path / "updates").iterdir())


def test_riesige_antwort_wird_abgebrochen(qtbot, github, updater):
    github.files["/latest"] = b" " * (updatedialog.SMALL * 8)
    with qtbot.waitSignal(updater.failed):
        updater.check()


def test_neuerungen_laden_nichts_nach_und_oeffnen_nur_github(qtbot, monkeypatch):
    opened = []
    monkeypatch.setattr(updatedialog.QDesktopServices, "openUrl", lambda u: opened.append(u.toString()))
    n = updatedialog.Notes('![x](file://server/freigabe/x.png) <img src="file:///etc/passwd"> Text')
    qtbot.addWidget(n)
    assert n.loadResource(2, QUrl("file:///etc/passwd")) is None and "Text" in n.toPlainText()
    for u in ("https://github.com/timompf/BuildWatch", "http://github.com/", "https://github.com.example.org/", "file:///etc/passwd",
              "https://github.com@example.org/", "https://a@github.com/"):
        n._open(QUrl(u))
    assert opened == ["https://github.com/timompf/BuildWatch"]


def test_hinweis_ueber_dem_plan(qtbot, github, window):
    github()
    window.banner.hide()
    window.updates._search()
    qtbot.waitUntil(window.banner.isVisible)
    assert "99.0.0" in window.banner.row.itemAt(0).widget().text()


def test_start_sucht_hoechstens_einmal_am_tag(window, monkeypatch):
    calls = []
    monkeypatch.setattr(updatedialog.QTimer, "singleShot", lambda *a: calls.append(a))
    u = Updates(window)
    u.start()
    assert len(calls) == 1
    QSettings().setValue(LAST, int(updatedialog.time.time()))
    u.start()
    QSettings().remove(LAST)
    QSettings().setValue(AUTO, False)
    u.start()
    QSettings().setValue(AUTO, True)
    u.updater.kind = ""  # aus dem Quellcode gestartet
    u.start()
    assert len(calls) == 1


def dialog(window, github, qtbot):
    github()
    u = window.updates.updater
    r = updates.verified(updates.parse(answer(), u.kind), sums(), signature(sums()))
    d = UpdateDialog(window, u, r)
    qtbot.addWidget(d)
    d.show()
    return d


def test_flatpak_laden_und_befehl_kopieren(qtbot, github, window, monkeypatch):
    opened = []
    monkeypatch.setattr(updatedialog.QDesktopServices, "openUrl", lambda u: opened.append(u.toLocalFile()))
    d = dialog(window, github, qtbot)
    assert "Punkt" in d.notes.toPlainText() and "msi" not in d.notes.toPlainText()
    d.go.click()
    assert not d.go.isEnabled()
    qtbot.waitUntil(lambda: d.go.isEnabled(), timeout=10_000)
    d.go.click()
    text = updatedialog.QGuiApplication.clipboard().text()
    assert text.startswith("flatpak install --user ") and "BuildWatch-99.0.0.flatpak" in text
    d.page.click()
    assert [Path(o) for o in opened] == [d.file]


@pytest.fixture
def portal(monkeypatch, source):
    """Stellvertreter für das Portal: `portal.now` ist die nächste Antwort."""
    module = pytest.importorskip("buildwatch.ui.portal", exc_type=ImportError)

    class Fake(module.Portal):
        now, calls = "done", 0

        def update(self):
            Fake.calls += 1
            self.progress.emit(40)
            if Fake.now == "done":
                updates.FLATPAK_REPLACED.touch()
            getattr(self, Fake.now).emit(*(["nicht erlaubt"] if Fake.now == "failed" else []))
    monkeypatch.setattr(module, "Portal", Fake)
    source()
    return Fake


def test_flatpak_installiert_auf_klick_und_startet_neu(qtbot, github, window, portal, monkeypatch):
    started = []
    monkeypatch.setattr(updates, "restart_flatpak", lambda: started.append(1))
    d = dialog(window, github, qtbot)
    assert d.go.text() == "Jetzt installieren" and not portal.calls  # erst nach der Bestätigung
    d.go.click()
    assert portal.calls == 1 and d.go.text() == "Jetzt neu starten" and "Installiert" in d.state.text()
    assert not any("99.0.0.flatpak" in a for a in github.asked)  # das Paket holt das System
    d.go.click()
    d.after()
    assert started and d.result()


@pytest.mark.parametrize("answer_", ["empty", "failed"])
def test_ohne_eingerichtete_quelle_hilft_der_befehl(qtbot, github, window, portal, answer_):
    portal.now = answer_
    d = dialog(window, github, qtbot)
    d.go.click()
    assert d.go.text() == "Laden und prüfen" and d.after is None
    d.go.click()
    qtbot.waitUntil(lambda: d.go.text() == "Befehl kopieren", timeout=10_000)
    d.go.click()
    assert "remote-modify" in updatedialog.QGuiApplication.clipboard().text()
    updates.FLATPAK_REPLACED.touch()  # im Terminal installiert
    qtbot.waitUntil(lambda: d.go.text() == "Jetzt neu starten", timeout=5000)


def test_nach_der_pruefung_veraendert(qtbot, github, window):
    d = dialog(window, github, qtbot)
    d.go.click()
    qtbot.waitUntil(lambda: d.go.isEnabled(), timeout=10_000)
    updatedialog.QGuiApplication.clipboard().clear()
    d.file.write_bytes(b"anderes")
    d.go.click()
    assert "verändert" in d.state.text() and not updatedialog.QGuiApplication.clipboard().text()
    d.go.click()  # lädt neu
    qtbot.waitUntil(lambda: d.go.text() == "Befehl kopieren", timeout=10_000)
    assert updates.intact(d.file, d.release)


def test_windows_wartet_auf_andere_fenster(qtbot, github, window, monkeypatch):
    done, others = [], [True]
    monkeypatch.setattr(updates, "install_windows", done.append)
    monkeypatch.setattr(window, "others_open", lambda: others[0])
    window.updates.updater.kind = "windows"
    d = dialog(window, github, qtbot)
    d.go.click()
    qtbot.waitUntil(lambda: d.go.isEnabled(), timeout=10_000)
    d.go.click()
    assert d.after is None and "anderen Fenster" in d.state.text() and not done
    others[0] = False
    d.file.write_bytes(b"anderes")
    d.go.click()
    assert d.after is None and "verändert" in d.state.text()
    d.go.click()
    qtbot.waitUntil(lambda: d.go.text() == "Schließen und installieren", timeout=10_000)
    d.go.click()
    d.after()
    assert done == [d.file]


def test_andere_fenster_erkannt(window):
    from buildwatch.ui.window import backup_lock
    assert not window.others_open()
    lock = backup_lock(window.data_dir / "sicherung-zweites.buildwatch")
    assert window.others_open()
    lock.close()
    assert not window.others_open()


def test_abbrechen_beendet_das_laden(qtbot, github, window, tmp_path):
    d = dialog(window, github, qtbot)
    said = []
    d.updater.failed.connect(said.append)
    d.go.click()
    d.reject()
    qtbot.waitUntil(lambda: d.updater.reply is None)
    qtbot.wait(50)
    assert not said and not list((tmp_path / "updates").iterdir())
