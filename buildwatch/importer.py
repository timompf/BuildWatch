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
