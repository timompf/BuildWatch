"""Updates aus den Veröffentlichungen bei GitHub: neueste Fassung lesen, Paket prüfen, Installation starten.

Ohne Oberfläche, die steht in ui/updatedialog.py. Geladen wird nur vom eigenen Repo, übernommen nur mit passender Prüfsumme.
"""
from __future__ import annotations

import os
import re
import subprocess
import sys
import tempfile
from dataclasses import dataclass
from pathlib import Path

from . import APP_ID

REPO = "https://github.com/timompf/BuildWatch"
LATEST = "https://api.github.com/repos/timompf/BuildWatch/releases/latest"
MAX_BYTES = 1 << 30
FLATPAK_INFO = Path("/.flatpak-info")
SUFFIX = {"flatpak": ".flatpak", "windows": ".msi"}


@dataclass(frozen=True)
class Release:
    version: str
    notes: str
    page: str
    name: str = ""  # Paket für diesen Rechner, leer: keines dabei
    url: str = ""
    size: int = 0
    sha256: str = ""


def kind() -> str:
    """Wie BuildWatch installiert ist. Leer: aus dem Quellcode gestartet."""
    if FLATPAK_INFO.exists():
        return "flatpak"
    if sys.platform == "win32" and Path(sys.executable).name.lower() == "buildwatch.exe":
        return "windows"
    return ""


def numbers(version: str) -> tuple[int, ...]:
    if not re.fullmatch(r"v?\d+(\.\d+){1,3}", version):
        raise ValueError(f"Keine Versionsnummer: {version}")
    v = [int(n) for n in version.removeprefix("v").split(".")]
    return tuple(v + [0] * (4 - len(v)))


def newer(version: str, than: str) -> bool:
    return numbers(version) > numbers(than)


def parse(data: dict, how: str) -> Release:
    """Antwort von GitHub. ValueError, wenn sie nicht die erwartete Form hat."""
    try:
        version = data["tag_name"].removeprefix("v")
        numbers(version)
        r = Release(version, data.get("body") or "", f"{REPO}/releases/tag/v{version}")
        name = f"BuildWatch-{version}{SUFFIX.get(how, '?')}"
        for a in data["assets"]:
            if a["name"] != name:
                continue
            url, size, digest = f"{REPO}/releases/download/v{version}/{name}", a["size"], a.get("digest") or ""
            if a["browser_download_url"].lower() == url.lower() and 0 < size <= MAX_BYTES and re.fullmatch(r"sha256:[0-9a-f]{64}", digest):
                return Release(version, r.notes, r.page, name, url, size, digest.removeprefix("sha256:"))
        return r
    except (KeyError, TypeError, AttributeError) as e:
        raise ValueError("Unerwartete Antwort von GitHub") from e


def scope(info: str) -> str:
    """„--user“ oder „--system“, je nachdem, wo das laufende Flatpak liegt."""
    path = re.search(r"^app-path=(.*)$", info, re.M)
    return "--system" if path and path[1].startswith("/var/lib/flatpak/") else "--user"


def flatpak_command(file: Path) -> list[str]:
    try:
        info = FLATPAK_INFO.read_text("utf-8")
    except OSError:
        info = ""
    return ["flatpak", "install", scope(info), "-y", "--noninteractive", str(file)]


def host(command: list[str]) -> list[str]:
    """Aufruf außerhalb der Sandbox, erlaubt durch „org.freedesktop.Flatpak“ in flatpak/metadata."""
    return ["flatpak-spawn", "--host", *command]


def restart_flatpak() -> None:
    """Nach dem Schließen aufrufen: startet die neue Fassung, sobald diese beendet ist."""
    subprocess.run(host(["sh", "-c", f"(sleep 1; exec flatpak run {APP_ID}) >/dev/null 2>&1 &"]), timeout=10, check=False)


def install_windows(file: Path) -> None:
    """Nach dem Schließen aufrufen: Der Installer kann nur ersetzen, was nicht mehr läuft. Danach startet BuildWatch neu.

    Pfade gehen über Umgebungsvariablen, damit Sonderzeichen im Benutzernamen nichts am Befehl ändern.
    """
    env = dict(os.environ, BW_MSI=str(file), BW_EXE=sys.executable)
    line = 'ping -n 3 127.0.0.1 >nul & start "" /wait msiexec /i "%BW_MSI%" /passive /norestart /l* "%BW_MSI%.log" & start "" "%BW_EXE%"'
    subprocess.Popen(f'cmd /d /s /c "{line}"', env=env, cwd=tempfile.gettempdir(),  # nicht im Programmordner, der wird ersetzt
                     creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
