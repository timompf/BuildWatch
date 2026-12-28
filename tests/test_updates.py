import hashlib
import json
import sys
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import pytest

pytest.importorskip("PySide6.QtNetwork")

from PySide6.QtCore import QSettings, QStandardPaths  # noqa: E402

from buildwatch import __version__, updates  # noqa: E402
from buildwatch.ui import updatedialog  # noqa: E402
from buildwatch.ui.updatedialog import AUTO, LAST, UpdateDialog, Updater, Updates  # noqa: E402

PACKAGE = b"paket" * 100_000


def answer(version="99.0.0", data=PACKAGE, **change):
    name = f"BuildWatch-{version}.flatpak"
    asset = {"name": name, "size": len(data), "digest": "sha256:" + hashlib.sha256(data).hexdigest(),
             "browser_download_url": f"{updates.REPO}/releases/download/v{version}/{name}", **change}
    return {"tag_name": f"v{version}", "body": "Kurz.\r\n\r\n## Installieren\r\n\r\n- msi\r\n\r\n## Neu\r\n\r\n- Punkt", "assets": [{"name": "SHA256SUMS"}, asset]}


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
    monkeypatch.setattr(updates, "REPO", base + "/r")
    monkeypatch.setattr(updates, "LATEST", base + "/latest")

    def put(data=PACKAGE, version="99.0.0", **change):
        a = answer(version, data, **change)
        files["/latest"] = json.dumps(a).encode()
        files[f"/r/releases/download/v{version}/BuildWatch-{version}.flatpak"] = PACKAGE
    put.files, put.asked = files, asked
    yield put
    s.shutdown()
    s.server_close()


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
    assert r.name == "BuildWatch-99.0.0.flatpak" and r.size == len(PACKAGE)
    assert not updates.parse(answer(), "windows").url
    assert not updates.parse(answer(), "").url


@pytest.mark.parametrize("change", [{"digest": None}, {"digest": "md5:1"}, {"size": 0}, {"size": 2 << 30},
                                    {"browser_download_url": "https://example.com/BuildWatch-99.0.0.flatpak"}])
def test_ohne_pruefsumme_oder_von_fremder_adresse_nie_laden(change):
    assert not updates.parse(answer(**change), "flatpak").url


@pytest.mark.parametrize("data", [{}, [], {"tag_name": None}, {"tag_name": "v1.0.0"}, {"tag_name": "neu", "assets": []}])
def test_unerwartete_antwort(data):
    with pytest.raises(ValueError):
        updates.parse(data, "flatpak")


def test_flatpak_behaelt_den_ort_der_installation():
    assert updates.scope("[Instance]\napp-path=/var/lib/flatpak/app/x/files\n") == "--system"
    assert updates.scope("[Instance]\napp-path=/home/a/.local/share/flatpak/app/x/files\n") == "--user"


def test_paket_mit_rechten_zum_installieren():
    meta = (Path(__file__).parents[1] / "flatpak" / "metadata").read_text("utf-8")
    assert "org.freedesktop.Flatpak=talk" in meta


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


@pytest.mark.parametrize("change", [{"digest": "sha256:" + "0" * 64}, {"size": len(PACKAGE) - 1}, {"size": len(PACKAGE) + 1}])
def test_falsche_datei_wird_verworfen(qtbot, github, updater, tmp_path, change):
    github(**change)
    with qtbot.waitSignal(updater.found) as s:
        updater.check()
    with qtbot.waitSignal(updater.failed) as why:
        updater.download(s.args[0])
    assert "verworfen" in why.args[0] and not list((tmp_path / "updates").iterdir())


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
    r = updates.parse(json.loads(github.files["/latest"]), "flatpak")
    d = UpdateDialog(window, u, r)
    qtbot.addWidget(d)
    d.show()
    return d


@pytest.mark.skipif(sys.platform == "win32", reason="Flatpak gibt es nur unter Linux")
@pytest.mark.parametrize("code", [0, 1])
def test_installieren(qtbot, github, window, monkeypatch, code):
    ran = []
    monkeypatch.setattr(updates, "host", lambda c: ran.append(c) or ["sh", "-c", f"echo Grund; exit {code}"])
    d = dialog(window, github, qtbot)
    assert "Punkt" in d.notes.toPlainText() and "msi" not in d.notes.toPlainText()
    d.go.click()
    assert not d.go.isEnabled()
    qtbot.waitUntil(lambda: d.go.isEnabled(), timeout=10_000)
    assert ran[0][:3] == ["flatpak", "install", "--user"] and ran[0][-1].endswith("BuildWatch-99.0.0.flatpak")
    if code:
        assert d.go.text() == "Befehl kopieren" and "Grund" in d.notes.toPlainText() and d.file.exists()
        d.go.click()
        assert d.after is None
    else:
        assert d.go.text() == "Jetzt neu starten" and d.file is None
        d.go.click()
        assert d.after is updates.restart_flatpak


def test_windows_wartet_auf_andere_fenster(qtbot, github, window, monkeypatch):
    done, others = [], [True]
    monkeypatch.setattr(updates, "install_windows", done.append)
    monkeypatch.setattr(window, "others_open", lambda: others[0])
    window.updates.updater.kind = "windows"
    d = dialog(window, github, qtbot)
    d.go.click()
    qtbot.waitUntil(lambda: d.go.isEnabled(), timeout=10_000)
    assert not done  # erst nach dem Schließen
    d.go.click()
    assert d.after is None and "anderen Fenster" in d.state.text()
    others[0] = False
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
