"""Projektdatei: ZIP mit projekt.json und den Planbildern."""
from __future__ import annotations

import json
import os
import shutil
import tempfile
import zipfile
import zlib
from pathlib import Path

from .model import Project

FORMAT = 1
MAIN = "projekt.json"


class StoreError(Exception):
    pass


def save(project: Project, path, _version: int = FORMAT) -> None:
    """Schreibt erst in eine Nebendatei, damit ein Abbruch nie die alte Datei zerstört."""
    path = Path(path)
    data = json.dumps({"format": _version, "projekt": project.to_dict()}, ensure_ascii=False, indent=1)
    fd, tmp = tempfile.mkstemp(dir=path.parent, prefix=".buildwatch-")
    try:
        with os.fdopen(fd, "wb") as f, zipfile.ZipFile(f, "w", zipfile.ZIP_DEFLATED) as z:
            z.writestr(MAIN, data)
            for s in project.sheets:
                if s.image:
                    z.writestr(zipfile.ZipInfo(f"plan/{s.id}.{s.image_ext}"), s.image)
        os.chmod(tmp, 0o644)
        try:
            os.replace(tmp, path)
        except OSError:  # manche Ordner (Freigaben, Portale) erlauben kein Umbenennen
            shutil.copyfile(tmp, path)
            os.unlink(tmp)
    except BaseException:
        if os.path.exists(tmp):
            os.unlink(tmp)
        raise


def load(path) -> Project:
    try:
        with zipfile.ZipFile(path) as z:
            data = json.loads(z.read(MAIN))
            if data.get("format", 0) > FORMAT:
                raise StoreError("Die Datei stammt aus einer neueren Version von BuildWatch.")
            p = Project.from_dict(data["projekt"])
            names = set(z.namelist())
            for s in p.sheets:
                n = f"plan/{s.id}.{s.image_ext}"
                if n in names:
                    s.image = z.read(n)
            return p
    except StoreError:
        raise
    except OSError as e:
        raise StoreError(f"Die Datei lässt sich nicht lesen: {e.strerror or e}") from e
    except (zipfile.BadZipFile, KeyError, ValueError, TypeError, AttributeError, EOFError, zlib.error) as e:
        raise StoreError("Die Datei ist beschädigt oder keine BuildWatch-Projektdatei.") from e
