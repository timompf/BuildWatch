"""Prüfungen im installierten Windows-Programm: BuildWatch.exe --python windows\\pruefen.py bausteine|tests|summe|update"""
import hashlib
import importlib
import os
import pkgutil
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

here = Path(__file__).resolve().parent


def bausteine(out: Path):
    import buildwatch
    assert Path(buildwatch.__file__).is_relative_to(Path(sys.executable).parent), buildwatch.__file__
    from PySide6.QtNetwork import QSslSocket
    from PySide6.QtWidgets import QApplication
    n = 0
    for m in pkgutil.walk_packages(buildwatch.__path__, "buildwatch."):
        if not m.name.endswith("__main__"):
            importlib.import_module(m.name)
            n += 1
    print(n, "Module geladen")
    assert QSslSocket.supportsSsl(), "keine verschlüsselte Verbindung"
    print("TLS:", QSslSocket.activeBackend(), QSslSocket.sslLibraryVersionString())
    app = QApplication([])
    print("Oberfläche:", app.platformName())

    from PySide6.QtCore import QSettings
    app.setOrganizationName(buildwatch.APP_NAME)
    app.setApplicationName(buildwatch.APP_NAME)
    s = QSettings()
    s.setValue("pruefung/wert", "ä")
    s.sync()
    assert s.status() == QSettings.Status.NoError and QSettings().value("pruefung/wert") == "ä", "Einstellungen gehen verloren"
    s.remove("pruefung")
    print("Einstellungen bleiben erhalten")

    from buildwatch import importer
    folder = out / "Pläne Łódź"  # Zeichen außerhalb der deutschen Codepage
    folder.mkdir(exist_ok=True)
    f = folder / "Grundriß.dwg"
    f.write_bytes((here / "probe.dwg").read_bytes())
    print("DWG:", importer.load_dwg(f).sheet.width, "Pixel breit")

    from PySide6.QtCore import Qt
    from PySide6.QtGui import QColor, QFont, QImage, QPainter
    from buildwatch import detect
    im = QImage(600, 160, QImage.Format.Format_RGB888)
    im.fill(QColor("white"))
    p = QPainter(im)
    p.setFont(QFont("Barlow", 48))
    p.drawText(im.rect(), Qt.AlignmentFlag.AlignCenter, "1:100")
    p.end()
    words = detect._ocr(importer.to_array(im)[:, :, 0].copy(), 1.0, 6)
    print("Texterkennung:", words)
    assert words, "Texterkennung findet nichts"

    from buildwatch.ui import mapdialog, theme
    theme.load_fonts()
    from PySide6.QtGui import QFontInfo
    print("Schrift:", QFontInfo(theme.font(14)).family())
    theme.apply(app)
    cls = next(c for c in vars(mapdialog).values() if isinstance(c, type) and hasattr(c, "find") and hasattr(c, "_found"))
    d = cls()
    d.show()

    def wait(cond, sec=40):
        end = time.monotonic() + sec
        while not cond() and time.monotonic() < end:
            app.processEvents()
            time.sleep(0.02)
        return cond()

    d.search.setText("Rathausmarkt 1, Hamburg")
    d.find()
    ok = wait(lambda: d.results.count() > 0)
    print("Haussuche:", d.results.count(), d.info.text())
    if ok:
        d.view.go(53.5503, 9.9927, 17)
    tiles = wait(lambda: len(d.view.tiles) > 3)
    print("Kacheln:", len(d.view.tiles), "Fehler:", len(d.view.errors))
    d.grab().save(str(out / "karte.png"))
    assert ok, "Haussuche ohne Ergebnis"
    assert tiles, "Karte lädt nicht"


def tests(platform: str):
    """Verteilt die Testdateien auf vier Läufe nebeneinander."""
    import subprocess
    big = ["test_ui.py", "test_docwindow.py", "test_review.py"]
    folder = here.parent / "tests"
    groups = [[b] for b in big] + [sorted(p.name for p in folder.glob("test_*.py") if p.name not in big)]
    env = dict(os.environ, QT_QPA_PLATFORM=platform)
    runs = [subprocess.Popen([sys.executable, "--python", __file__, "teil", *(str(folder / n) for n in g)], text=True, encoding="utf-8",
                             errors="replace", stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, env=env) for g in groups]
    with ThreadPoolExecutor() as pool:
        for out in pool.map(lambda r: r.communicate()[0], runs):
            print(out)
    return max(r.returncode for r in runs)


def teil(files):
    sys.path.insert(0, str(here.parent / "pruef-lib"))
    # QtTest gehört nicht ins Paket. Alles andere kommt weiter aus dem installierten Programm.
    import PySide6
    qt = here.parent / "pruef-qt" / "PySide6"
    PySide6.__path__.append(str(qt))
    os.add_dll_directory(str(Path(PySide6.__file__).parent))
    os.add_dll_directory(str(qt))
    import pytest
    return pytest.main(["-q", "--tb=short", "-p", "no:cacheprovider", *files])


def renumber(msi: Path, version: str):
    """Macht aus dem Paket eine neuere Fassung mit eigener Kennung. Windows ersetzt nur dann, sonst repariert es."""
    import ctypes
    import uuid
    from ctypes import byref, c_uint, c_void_p, c_wchar_p
    api = ctypes.WinDLL("msi")

    def do(name, *a):
        rc = getattr(api, name)(*a)
        assert not rc, f"{name}: {rc}"
    db, view, info = c_uint(), c_uint(), c_uint()
    do("MsiOpenDatabaseW", c_wchar_p(str(msi)), c_void_p(1), byref(db))
    for k, v in (("ProductCode", f"{{{uuid.uuid4()}}}".upper()), ("ProductVersion", version)):
        do("MsiDatabaseOpenViewW", db, c_wchar_p(f"UPDATE `Property` SET `Value`='{v}' WHERE `Property`='{k}'"), byref(view))
        do("MsiViewExecute", view, 0)
        do("MsiViewClose", view)
        do("MsiCloseHandle", view)
    do("MsiGetSummaryInformationW", db, None, 1, byref(info))
    do("MsiSummaryInfoSetPropertyW", info, 9, 30, 0, None, c_wchar_p(f"{{{uuid.uuid4()}}}".upper()))  # Kennung der Datei
    do("MsiSummaryInfoPersist", info)
    do("MsiCloseHandle", info)
    do("MsiDatabaseCommit", db)
    do("MsiCloseHandle", db)


def update(msi: Path):
    """Installiert wie das Update im Programm. Danach muss BuildWatch von selbst wieder starten."""
    renumber(msi, "99.0.0")
    from buildwatch import updates
    assert updates.kind() == "windows", sys.executable
    updates.install_windows(msi)


def summe(root: Path):
    """Eine Prüfsumme je Teil: zeigt, ob zwei Bauten denselben Inhalt haben."""
    parts = {}
    for f in sorted((p for p in root.rglob("*") if p.is_file()), key=lambda p: p.relative_to(root).as_posix()):
        rel = f.relative_to(root)
        parts.setdefault(rel.parts[0] if rel.parts[0] != "app" else "/".join(rel.parts[:2]), hashlib.sha256()).update(
            rel.as_posix().encode() + hashlib.sha256(f.read_bytes()).digest())
    for k in sorted(parts):
        print(parts[k].hexdigest()[:16], k)


if __name__ == "__main__":
    if sys.argv[1] == "tests":
        sys.exit(tests(sys.argv[2]))
    if sys.argv[1] == "teil":
        sys.exit(teil(sys.argv[2:]))
    {"bausteine": bausteine, "summe": summe, "update": update}[sys.argv[1]](Path(sys.argv[2]).resolve())
