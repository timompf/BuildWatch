"""Prüfungen im installierten Windows-Programm: BuildWatch.exe --python windows\\pruefen.py bausteine|tests|summe"""
import hashlib
import importlib
import os
import pkgutil
import sys
import time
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

    import ezdxf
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


def tests():
    sys.path.insert(0, str(here.parent / "pruef-lib"))
    # QtTest gehört nicht ins Paket. Alles andere kommt weiter aus dem installierten Programm.
    import PySide6
    qt = here.parent / "pruef-qt" / "PySide6"
    PySide6.__path__.append(str(qt))
    os.add_dll_directory(str(Path(PySide6.__file__).parent))
    os.add_dll_directory(str(qt))
    import pytest
    return pytest.main(["-q", "-p", "no:cacheprovider", str(here.parent / "tests")])


def summe(root: Path):
    """Eine Prüfsumme je Teil: zeigt, ob zwei Bauten denselben Inhalt haben."""
    parts = {}
    for f in sorted(p for p in root.rglob("*") if p.is_file()):
        rel = f.relative_to(root)
        parts.setdefault(rel.parts[0] if rel.parts[0] != "app" else "/".join(rel.parts[:2]), hashlib.sha256()).update(
            rel.as_posix().encode() + hashlib.sha256(f.read_bytes()).digest())
    for k in sorted(parts):
        print(parts[k].hexdigest()[:16], k)


if __name__ == "__main__":
    if sys.argv[1] == "tests":
        sys.exit(tests())
    {"bausteine": bausteine, "summe": summe}[sys.argv[1]](Path(sys.argv[2]).resolve())
