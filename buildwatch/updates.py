"""Updates aus den Veröffentlichungen bei GitHub: neueste Fassung lesen, Paket prüfen, Installation starten.

Ohne Oberfläche, die steht in ui/updatedialog.py. Der Antwort von GitHub wird nicht geglaubt: Übernommen wird nur, was in der
Liste der Prüfsummen steht und mit einem Schlüssel aus KEYS signiert ist. Das macht der Ablauf „Release“, zur Reserve signieren.sh.
"""
from __future__ import annotations

import base64
import binascii
import hashlib
import os
import re
import shlex
import subprocess
import sys
import tempfile
from dataclasses import dataclass, replace
from pathlib import Path

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey

REPO = "https://github.com/timompf/BuildWatch"
LATEST = "https://api.github.com/repos/timompf/BuildWatch/releases/latest"
# Öffentliche Schlüssel (Ed25519, Base64). Zum Wechseln den neuen dazusetzen und den alten erst eine Fassung später entfernen.
# Ohne Eintrag installiert BuildWatch keine Updates.
KEYS: tuple[str, ...] = (
    "/+2ftc/koUo91RsbhlgxyXlHobhBdkCjrOvYNrWdyws=",  # Timon, 28.12.2026, Reserve
    "j2gx1rIoznbkat9hBi8MIwg258jc1Wqe6RCjku1j9Bg=",  # GitHub, Ablauf „Release“, 29.12.2026
)
SUMS, SIGNATURE = "SHA256SUMS", "SHA256SUMS.sig"
MAX_BYTES = 1 << 30
FLATPAK_INFO = Path("/.flatpak-info")
FLATPAK_REPLACED = Path("/app/.updated")  # legt Flatpak an, sobald eine neuere Fassung installiert ist als die laufende
# Quelle, aus der Flatpak selbst aktualisiert, und ihr öffentlicher GPG-Schlüssel (./signieren.sh flatpak). Ohne Schlüssel gibt es sie nicht.
FLATPAK_ID = "io.github.timompf.BuildWatch"
SOURCE = "https://timompf.github.io/BuildWatch/flatpak/"
SOURCE_KEY = Path(__file__).with_name("data") / "flatpak.asc"
SUFFIX = {"flatpak": ".flatpak", "windows": ".msi"}


@dataclass(frozen=True)
class Release:
    version: str
    notes: str
    page: str
    name: str = ""  # Paket für diesen Rechner, leer: keines dabei
    size: int = 0
    signed: bool = False  # Liste der Prüfsummen und Signatur liegen bei
    sha256: str = ""  # erst nach `verified`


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
    """Antwort von GitHub. ValueError, wenn sie nicht die erwartete Form hat.

    Ihr wird nur geglaubt, dass es etwas gibt. Was installiert werden darf, entscheidet allein `verified`.
    """
    try:
        version = data["tag_name"].removeprefix("v")
        numbers(version)
        name = f"BuildWatch-{version}{SUFFIX.get(how, '?')}"
        files = {a["name"]: a["size"] for a in data["assets"]}
        r = Release(version, data.get("body") or "", f"{REPO}/releases/tag/v{version}", signed=SUMS in files and SIGNATURE in files)
        size = files.get(name, 0)
        return replace(r, name=name, size=size) if 0 < size <= MAX_BYTES else r
    except (KeyError, TypeError, AttributeError) as e:
        raise ValueError("Unerwartete Antwort von GitHub") from e


def address(release: Release, name: str) -> str:
    """Immer selbst gebildet, nie aus der Antwort übernommen."""
    return f"{REPO}/releases/download/v{release.version}/{name}"


def verified(release: Release, sums: bytes, signature: bytes, keys=None) -> Release:
    """Trägt die Prüfsumme des Pakets ein, wenn die Liste mit einem der hinterlegten Schlüssel signiert ist. Sonst ValueError.

    Der Dateiname enthält die Version. Eine alte, echte Liste unter neuer Nummer fällt deshalb durch.
    """
    try:
        raw = base64.b64decode(signature.strip(), validate=True)
    except binascii.Error as e:
        raise ValueError("Signatur unlesbar") from e
    for key in KEYS if keys is None else keys:
        try:
            Ed25519PublicKey.from_public_bytes(base64.b64decode(key)).verify(raw, sums)
            break
        except InvalidSignature:
            pass
    else:
        raise ValueError("Signatur ungültig")
    found = re.findall(rf"^([0-9a-f]{{64}}) [ *]{re.escape(release.name)}$", sums.decode("utf-8", "replace"), re.M)
    if len(found) != 1:
        raise ValueError("Paket fehlt in der signierten Liste")
    return replace(release, sha256=found[0])


def intact(file: Path, release: Release) -> bool:
    try:
        with open(file, "rb") as f:
            return bool(release.sha256) and hashlib.file_digest(f, "sha256").hexdigest() == release.sha256
    except OSError:
        return False


def scope(info: str) -> str:
    """„--user“ oder „--system“, je nachdem, wo das laufende Flatpak liegt."""
    path = re.search(r"^app-path=(.*)$", info, re.M)
    return "--system" if path and path[1].startswith("/var/lib/flatpak/") else "--user"


def flatpak_command(file: Path) -> str:
    """Zum Kopieren. Selbst ausführen kann BuildWatch ihn nicht, dafür müsste es die Sandbox verlassen dürfen.

    Der zweite Teil trägt die Quelle für weitere Updates ein, immer zusammen mit dem Schlüssel. Deshalb steht die Adresse nicht
    im Paket: Über eine ältere Installation gelegt, übernähme Flatpak sie, ohne die Signaturen zu prüfen.
    """
    try:
        where = scope(FLATPAK_INFO.read_text("utf-8"))
    except OSError:
        where = "--user"
    line = shlex.join(["flatpak", "install", where, str(file)])
    if not SOURCE_KEY.exists():
        return line
    key = file.with_name("flatpak.asc")  # das Paket selbst sieht nur die Sandbox
    key.write_bytes(SOURCE_KEY.read_bytes())
    change = shlex.join(["flatpak", "remote-modify", where, f"--url={SOURCE}", f"--gpg-import={key}", "--gpg-verify"])
    return f'{line} && {change} "$(flatpak info {where} --show-origin {FLATPAK_ID})"'


def restart_flatpak() -> None:
    """Startet die neu installierte Fassung, in ihrer eigenen Sandbox. Nach dem Schließen aufrufen."""
    p = subprocess.Popen(["flatpak-spawn", "--latest-version", "buildwatch"], stdin=subprocess.DEVNULL)
    try:
        p.wait(5)  # Der Auftrag muss beim System sein, bevor diese Sandbox endet
    except subprocess.TimeoutExpired:
        pass


def install_windows(file: Path) -> None:
    """Nach dem Schließen aufrufen: Der Installer kann nur ersetzen, was nicht mehr läuft. Danach startet BuildWatch neu.

    Pfade gehen über Umgebungsvariablen, damit Sonderzeichen im Benutzernamen nichts am Befehl ändern.
    """
    env = dict(os.environ, BW_MSI=str(file), BW_EXE=sys.executable)
    line = 'ping -n 3 127.0.0.1 >nul & start "" /wait msiexec /i "%BW_MSI%" /passive /norestart /l* "%BW_MSI%.log" & start "" "%BW_EXE%"'
    subprocess.Popen(f'cmd /d /s /c "{line}"', env=env, cwd=tempfile.gettempdir(),  # nicht im Programmordner, der wird ersetzt
                     creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
