"""Pläne einlesen: Bilder und PDF-Seiten werden zu einem Sheet."""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from PySide6.QtCore import QBuffer, QByteArray, QIODevice
from PySide6.QtGui import QImage, QImageReader

from .model import Sheet

MAX_PIXELS = 60_000_000
IMAGE_EXT = ("png", "jpg", "jpeg", "webp", "bmp", "tif", "tiff", "gif", "svg")


class ImportFailed(Exception):
    pass


@dataclass
class Imported:
    sheet: Sheet
    image: QImage
    pdf_m_per_px: float | None = None  # Papiermeter je Pixel
    pdf_text: str = ""


def encode(img: QImage) -> tuple[bytes, str]:
    """Verlustfrei als PNG, große Fotos als JPEG hoher Güte."""
    fmt = "png"
    ba = QByteArray()
    buf = QBuffer(ba)
    buf.open(QIODevice.OpenModeFlag.WriteOnly)
    img.save(buf, "PNG")
    if ba.size() > 12_000_000 and not img.hasAlphaChannel():
        jpg = QByteArray()
        b2 = QBuffer(jpg)
        b2.open(QIODevice.OpenModeFlag.WriteOnly)
        if img.save(b2, "JPEG", 93) and jpg.size() < ba.size() / 2:
            ba, fmt = jpg, "jpg"
    return bytes(ba.data()), fmt


def jpeg(img: QImage, quality: int = 88) -> bytes:
    ba = QByteArray()
    buf = QBuffer(ba)
    buf.open(QIODevice.OpenModeFlag.WriteOnly)
    img.convertToFormat(QImage.Format.Format_RGB32).save(buf, "JPEG", quality)
    return bytes(ba.data())


def from_image(img: QImage, name: str) -> Imported:
    if img.isNull() or img.width() < 2 or img.height() < 2:
        raise ImportFailed("Das Bild ist leer oder das Format wird nicht unterstützt.")
    img = _limit(img)
    if img.hasAlphaChannel():  # durchsichtige Pläne auf Weiß legen
        from PySide6.QtGui import QPainter
        flat = QImage(img.size(), QImage.Format.Format_RGB32)
        flat.fill(0xFFFFFFFF)
        p = QPainter(flat)
        p.drawImage(0, 0, img)
        p.end()
        img = flat
    data, ext = encode(img)
    return Imported(Sheet(name=name, image=data, image_ext=ext, width=img.width(), height=img.height()), img)


def _limit(img: QImage) -> QImage:
    from PySide6.QtCore import Qt
    n = img.width() * img.height()
    if n <= MAX_PIXELS:
        return img
    f = (MAX_PIXELS / n) ** 0.5
    return img.scaled(int(img.width() * f), int(img.height() * f), Qt.AspectRatioMode.KeepAspectRatio,
                      Qt.TransformationMode.SmoothTransformation)


def load_image(path) -> Imported:
    QImageReader.setAllocationLimit(2048)
    r = QImageReader(str(path))
    r.setAutoTransform(True)
    size = r.size()
    if size.isValid() and size.width() * size.height() > MAX_PIXELS:
        f = (MAX_PIXELS / (size.width() * size.height())) ** 0.5
        r.setScaledSize(size * f)
    img = r.read()
    if img.isNull():
        raise ImportFailed(f"„{Path(path).name}“ lässt sich nicht als Bild öffnen: {r.errorString()}")
    return from_image(img, Path(path).stem)


def pdf_pages(path) -> int:
    import pypdfium2 as pdfium
    try:
        doc = pdfium.PdfDocument(str(path))
        n = len(doc)
        doc.close()
        return n
    except pdfium.PdfiumError as e:
        raise ImportFailed(f"„{Path(path).name}“ ist keine lesbare PDF oder durch ein Kennwort geschützt.") from e


def load_pdf(path, page: int = 0, dpi: float = 200) -> Imported:
    import pypdfium2 as pdfium
    try:
        doc = pdfium.PdfDocument(str(path))
        pg = doc[page]
        w, h = pg.get_size()  # Punkte, 1/72 Zoll
        scale = min(dpi / 72, 7000 / max(w, h), (MAX_PIXELS / (w * h)) ** 0.5)
        bmp = pg.render(scale=scale, rev_byteorder=True)
        arr = bmp.to_numpy()[:, :, :3].copy()
        text = pg.get_textpage().get_text_bounded()
        count = len(doc)
        doc.close()
    except pdfium.PdfiumError as e:
        raise ImportFailed(f"Seite {page + 1} von „{Path(path).name}“ lässt sich nicht lesen.") from e
    img = QImage(arr.data, arr.shape[1], arr.shape[0], arr.strides[0], QImage.Format.Format_RGB888).copy()
    name = Path(path).stem + (f" S. {page + 1}" if count > 1 else "")
    out = from_image(img, name)
    out.pdf_m_per_px = 0.0254 / 72 / scale
    out.pdf_text = text
    return out


def to_array(img: QImage):
    import numpy as np
    im = img.convertToFormat(QImage.Format.Format_RGB888)
    a = np.frombuffer(im.constBits(), np.uint8, count=im.sizeInBytes())
    return a.reshape(im.height(), im.bytesPerLine())[:, :im.width() * 3].reshape(im.height(), im.width(), 3).copy()


# --- DXF und DWG ---
def dwg2dxf() -> str | None:
    """LibreDWG liegt als eigenes Programm neben BuildWatch."""
    import shutil
    import sys
    if sys.platform == "win32":
        exe = Path(sys.executable).parent / "dwg2dxf" / "dwg2dxf.exe"
        return str(exe) if exe.is_file() else None
    return shutil.which("dwg2dxf")


def load_dwg(path) -> Imported:
    import shutil
    import subprocess
    import tempfile
    tool = dwg2dxf()
    if not tool:
        raise ImportFailed("DWG-Dateien lassen sich hier nicht lesen. Die Zeichnung bitte als DXF oder PDF speichern.")
    with tempfile.TemporaryDirectory() as tmp:
        out = Path(tmp) / "plan.dxf"
        try:
            # Kopie mit festem Namen: Unter Windows kennt das Programm nur Zeichen der Codepage.
            shutil.copyfile(path, Path(tmp) / "plan.dwg")
            subprocess.run([tool, "-y", "-o", out.name, "plan.dwg"], cwd=tmp, stdin=subprocess.DEVNULL, capture_output=True,
                           timeout=120, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        except (subprocess.TimeoutExpired, OSError) as e:
            raise ImportFailed(f"„{Path(path).name}“ lässt sich nicht lesen. Die Zeichnung bitte als DXF oder PDF speichern.") from e
        if not out.exists() or not out.stat().st_size:  # der Rückgabewert meldet auch harmlose Warnungen
            raise ImportFailed(f"„{Path(path).name}“ lässt sich nicht lesen. Die Zeichnung bitte als DXF oder PDF speichern.")
        return load_dxf(out, Path(path).stem)


def load_dxf(path, name: str | None = None, side: int = 5000) -> Imported:
    """Zeichnet den Modellbereich. Der Maßstab stammt aus der Einheit der Zeichnung."""
    import numpy as np
    from ezdxf import DXFError, recover, units
    from ezdxf.addons.drawing import Frontend, RenderContext, layout, svg
    from ezdxf.addons.drawing.config import BackgroundPolicy, ColorPolicy, Configuration, LineweightPolicy
    title = name or Path(path).stem
    broken = f"„{title}“ lässt sich nicht als DXF lesen."
    try:
        doc, _ = recover.readfile(str(path))
        msp = doc.modelspace()
        ctx = RenderContext(doc)
        back = svg.SVGBackend()
        cfg = Configuration(background_policy=BackgroundPolicy.WHITE, color_policy=ColorPolicy.COLOR, lineweight_policy=LineweightPolicy.RELATIVE,
                            min_lineweight=0.1)
        Frontend(ctx, back, config=cfg).draw_layout(msp, finalize=True)
        player = back.player()
        boxes = [b for r, _ in player.recordings() if (b := r.bbox()).has_data]
    except (DXFError, OSError, ValueError, KeyError, AttributeError, TypeError, IndexError) as e:
        raise ImportFailed(broken) from e
    if not boxes:
        raise ImportFailed(f"„{title}“ enthält im Modellbereich nichts zum Zeichnen.")
    lo = np.array([(b.extmin.x, b.extmin.y) for b in boxes])
    hi = np.array([(b.extmax.x, b.extmax.y) for b in boxes])
    a, b = _core(lo, hi)
    w, h = b - a
    if not (np.isfinite([w, h]).all() and w > 0 and h > 0):
        raise ImportFailed(broken)
    from ezdxf.math import BoundingBox2d, Vec2
    player.crop_rect(Vec2(a), Vec2(b), max(w, h) / 5000)
    pad = max(w, h) * 0.02
    a, b, w, h = a - pad, b + pad, w + 2 * pad, h + 2 * pad
    k = side / max(w, h)
    page = layout.Page(w * k / 10, h * k / 10, layout.Units.mm, layout.Margins.all(0))
    back2 = svg.SVGBackend()
    player.replay(back2)
    text = back2.get_string(page, settings=layout.Settings(fit_page=True, output_layers=False, max_stroke_width=0.0016, min_stroke_width=0.35), render_box=BoundingBox2d([Vec2(a), Vec2(b)]))
    img = _svg_image(_darken(text).encode(), round(w * k), round(h * k))
    out = from_image(img, title)
    unit = units.conversion_factor(doc.units, units.M) if doc.units else 0
    size = max(w, h) * unit
    if 1 < size < 50_000:  # sonst ist die eingetragene Einheit offensichtlich falsch
        out.sheet.m_per_px = float(size) / max(out.sheet.width, out.sheet.height)
        out.sheet.scale_source = f"aus der Zeichnung, Einheit {UNITS.get(doc.units, 'laut Datei')}"
    return out


UNITS = {1: "Zoll", 2: "Fuß", 4: "mm", 5: "cm", 6: "m", 14: "dm"}


def _core(lo, hi):
    """Umfang ohne einzelne Elemente, die weit abseits liegen, wie sie in vielen Zeichnungen vorkommen."""
    import numpy as np
    mid = (lo + hi) / 2
    q1, q3 = np.quantile(mid, 0.02, axis=0), np.quantile(mid, 0.98, axis=0)
    span = np.maximum(q3 - q1, (q3 - q1).max() * 0.2)
    if not span.max():
        return lo.min(axis=0), hi.max(axis=0)
    ok = ((mid >= q1 - span) & (mid <= q3 + span)).all(axis=1)
    return lo[ok].min(axis=0), hi[ok].max(axis=0)


def _darken(svg: str) -> str:
    """Helle Linienfarben sind für dunklen Hintergrund gedacht und auf Weiß kaum zu sehen."""
    import re

    def dark(m):
        r, g, b = (int(m[1][i:i + 2], 16) for i in (0, 2, 4))
        luma = 0.3 * r + 0.59 * g + 0.11 * b
        if luma <= 130 or r == g == b == 255:  # Weiß deckt ab
            return m[0]
        return "#" + "".join(f"{int(v * 130 / luma):02x}" for v in (r, g, b))
    return re.sub(r"#([0-9a-fA-F]{6})\b", dark, svg)


def _svg_image(data: bytes, w: int, h: int) -> QImage:
    from PySide6.QtCore import QSize
    buf = QBuffer()
    buf.setData(QByteArray(data))
    buf.open(QIODevice.OpenModeFlag.ReadOnly)
    r = QImageReader(buf, b"svg")
    r.setScaledSize(QSize(w, h))
    return r.read()
