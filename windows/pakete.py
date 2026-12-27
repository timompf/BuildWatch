"""Prüft und kürzt den Programmordner für Windows.

prune  DIR: entfernt, was BuildWatch nicht braucht
check  DIR: Jede DLL, die ein Programmteil verlangt, muss beiliegen oder zu Windows gehören.
            Wine und die Tests sehen das nicht, weil dort Ersatz vorhanden ist.
"""
import re
import shutil
import sys
from pathlib import Path

import pefile

MODULES = {"QtCore", "QtGui", "QtWidgets", "QtNetwork", "QtSvg"}
PLUGINS = {"iconengines", "imageformats", "networkinformation", "platforms", "styles", "tls"}
SKIP = re.compile(r"qpdf|qdirect2d|qminimal|qcertonly|qopenssl")
STDLIB = {"test", "idlelib", "tkinter", "turtledemo", "ensurepip", "site-packages", "venv", "pydoc_data", "lib2to3"}
# Bestandteile von Windows 10 und 11
WINDOWS = {"kernel32", "user32", "gdi32", "advapi32", "shell32", "ole32", "oleaut32", "ws2_32", "version", "ucrtbase", "msvcrt",
           "bcrypt", "bcryptprimitives", "crypt32", "ncrypt", "secur32", "rpcrt4", "shlwapi", "shcore", "imm32", "winmm", "dwmapi", "uxtheme",
           "d3d9", "d3d11", "d3d12", "dxgi", "dwrite", "d2d1", "dcomp", "comdlg32", "comctl32", "iphlpapi", "dnsapi", "netapi32",
           "userenv", "authz", "mpr", "wtsapi32", "setupapi", "winspool.drv", "uiautomationcore", "wldap32", "normaliz",
           "ntdll", "propsys", "powrprof", "cfgmgr32", "msimg32", "opengl32", "usp10", "winhttp", "avicap32", "avifil32", "msvfw32",
           "pdh", "psapi", "bthprops.cpl", "d3dcompiler_47", "synchronization", "runtimeobject", "icuuc", "icuin", "icu",
           "wintrust", "mscms", "windowscodecs", "mf", "mfplat", "mfreadwrite"}


def rm(p):
    shutil.rmtree(p) if p.is_dir() else p.unlink()


def imports(f):
    pe = pefile.PE(str(f), fast_load=True)
    pe.parse_data_directories([pefile.DIRECTORY_ENTRY["IMAGE_DIRECTORY_ENTRY_IMPORT"],
                               pefile.DIRECTORY_ENTRY["IMAGE_DIRECTORY_ENTRY_DELAY_IMPORT"]])
    out = {e.dll.decode().lower() for a in ("DIRECTORY_ENTRY_IMPORT", "DIRECTORY_ENTRY_DELAY_IMPORT") for e in getattr(pe, a, [])}
    pe.close()
    return out


def binaries(root):
    return [p for p in root.rglob("*") if p.suffix.lower() in (".dll", ".pyd", ".exe")]


def prune(root):
    lib, app = root / "Lib", root / "app"
    for p in list(lib.iterdir()):
        if p.name in STDLIB:
            rm(p)
    for n in ("bin", "Scripts"):
        if (app / n).exists():
            rm(app / n)
    for pkg in ("numpy", "shapely", "ezdxf"):
        for p in [p for p in (app / pkg).rglob("tests") if p.is_dir()]:
            shutil.rmtree(p, ignore_errors=True)
    for p in list(app.rglob("*")):
        if p.suffix in (".pyi", ".c", ".h", ".lib", ".pyx", ".pxd", ".pdb") and p.is_file():
            p.unlink()
    for p in (app / "cv2").glob("opencv_videoio_ffmpeg*"):  # nur für Videodateien
        p.unlink()
    shutil.rmtree(app / "shiboken6" / "lib", ignore_errors=True)
    qt = app / "PySide6"
    for p in list(qt.iterdir()):
        stem = p.name.split(".")[0]
        if p.suffix == ".py" or stem in ("support", "plugins", "translations", "pyside6") or p.suffix == ".pyd" and stem in MODULES:
            continue
        if p.suffix == ".dll" and stem != "opengl32sw":
            continue  # entscheidet sich unten
        rm(p)
    for p in list((qt / "plugins").iterdir()):
        if p.name not in PLUGINS:
            rm(p)
    for p in list((qt / "plugins").rglob("*.dll")):
        if SKIP.search(p.name):
            p.unlink()
    for p in list((qt / "translations").iterdir()):
        if not re.fullmatch(r"qt(base)?_de\.qm", p.name):
            rm(p)
    libs = {p.name.lower(): p for p in qt.glob("*.dll")}
    need, todo = set(), list(qt.glob("*.pyd")) + list((qt / "plugins").rglob("*.dll")) + [app / "shiboken6" / "Shiboken.pyd"]
    while todo:
        for n in imports(todo.pop()):
            if n in libs and n not in need:
                need.add(n)
                todo.append(libs[n])
    for n, p in libs.items():
        if n not in need:
            p.unlink()


def check(root):
    base = {p.name.lower() for p in root.glob("*.dll")}
    bad = []
    for f in binaries(root):
        near = {p.name.lower() for p in f.parent.glob("*.dll")} | base
        if "app" in f.relative_to(root).parts:
            pkg = root / "app" / f.relative_to(root / "app").parts[0]
            near |= {p.name.lower() for p in pkg.glob("*.dll")} | {p.name.lower() for p in Path(f"{pkg}.libs").glob("*.dll")}
            if pkg.name == "PySide6":
                near |= {p.name.lower() for p in (root / "app" / "shiboken6").glob("*.dll")}
        for n in sorted(imports(f)):
            if n in near or n.startswith(("api-ms-win-", "ext-ms-win-")) or n.removesuffix(".dll") in WINDOWS:
                continue
            bad.append(f"{f.relative_to(root)}: {n}")
    if bad:
        sys.exit("Fehlende Bibliotheken:\n" + "\n".join(bad))
    print(len(binaries(root)), "Programmteile geprüft, Bibliotheken vollständig")


{"prune": prune, "check": check}[sys.argv[1]](Path(sys.argv[2]))
