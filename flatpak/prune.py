"""Entfernt aus PySide6 alles, was BuildWatch nicht braucht: behält die genutzten Module
und alle Bibliotheken, von denen sie und die Plugins abhängen."""
import re
import shutil
import subprocess
import sys
from pathlib import Path

root = Path(sys.argv[1])
MODULES = {"QtCore", "QtGui", "QtWidgets", "QtNetwork", "QtSvg", "QtDBus"}
PLUGINS = {"iconengines", "imageformats", "networkinformation", "platforminputcontexts", "platforms", "platformthemes",
           "tls", "wayland-decoration-client", "wayland-graphics-integration-client", "wayland-shell-integration",
           "xcbglintegrations"}
SKIP = re.compile(r"virtualkeyboard|eglfs|linuxfb|vkkhr|vnc|minimalegl|qpdf")
KEEP = {"__init__.py", "_config.py", "_git_pyside_version.py", "support", "Qt", "py.typed"}

for p in root.iterdir():
    if p.name in KEEP or p.name.split(".")[0] in MODULES and p.suffix == ".so" or p.name.startswith("libpyside6.abi3"):
        continue
    shutil.rmtree(p) if p.is_dir() else p.unlink()
qt = root / "Qt"
for p in qt.iterdir():
    if p.name not in ("lib", "plugins", "translations"):
        shutil.rmtree(p) if p.is_dir() else p.unlink()
for p in (qt / "plugins").iterdir():
    if p.name not in PLUGINS:
        shutil.rmtree(p)
for p in (qt / "plugins").rglob("*.so"):
    if SKIP.search(p.name):
        p.unlink()
for p in (qt / "translations").iterdir():
    if not re.fullmatch(r"qt(base)?_de\.qm", p.name):
        shutil.rmtree(p) if p.is_dir() else p.unlink()

libs = {p.name: p for p in (qt / "lib").iterdir()}
need, todo = set(), list(root.glob("*.so*")) + list((qt / "plugins").rglob("*.so"))
while todo:
    out = subprocess.run(["readelf", "-d", str(todo.pop())], capture_output=True, text=True, check=True).stdout
    for n in re.findall(r"\(NEEDED\).*\[(.+?)\]", out):
        if n in libs and n not in need:
            need.add(n)
            todo.append(libs[n])
for n, p in libs.items():
    if n not in need:
        shutil.rmtree(p) if p.is_dir() else p.unlink()
