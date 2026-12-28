"""Datenblatt je Modell: was die Kamera kann, was sich verstellen lässt und wie das den Sichtbereich ändert."""
from __future__ import annotations

import math
from html import escape

from PySide6.QtCore import QMarginsF, QPointF, QRectF, Qt, QUrl
from PySide6.QtGui import QColor, QImage, QPageLayout, QPageSize, QPainter, QPalette, QPdfWriter, QPen, QTextDocument
from PySide6.QtWidgets import QDialog, QDialogButtonBox, QFileDialog, QMessageBox, QTextBrowser, QVBoxLayout

from .. import alarm, catalog, limits, optics, products
from ..model import Settings
from . import makersheet, theme
from .render import num
from .widgets import button, fixed_scroll

W, H = 640, 230  # Zeichnung in Punkten, gerechnet wird mit doppelter Auflösung
FLAGS = {"kennzeichen": "Kennzeichenerfassung", "radar": "Radar", "weisslicht": "Weißlicht", "edelstahl": "Gehäuse aus Edelstahl",
         "fahrzeug": "für Fahrzeuge", "eis": "elektronische Bildstabilisierung", "ki": "Objekterkennung im Gerät"}


def _deg(v: float) -> str:
    return num(v, 0 if v % 1 == 0 else 1) + "°"


def _trim(v: float, digits: int = 2) -> str:
    """Zahl ohne überflüssige Nullen."""
    return f"{v:.{digits}f}".rstrip("0").rstrip(".").replace(".", ",").replace("-", "−") if digits else num(v, 0)


def _far(m: float) -> str:
    return "–" if m < 0.05 else f"{num(m, 0 if m >= 100 else 1)} m"


def far_limit(p: products.Product, mount: str, end: int, height: float) -> float | None:
    """Bis zu welcher Entfernung ein Gesicht im Bild bleibt, wenn die Kamera so flach wie möglich steht. None = nicht begrenzt."""
    lim = limits.tilt_for(p, mount)
    d = products.create(p, 0, 0)
    products.set_hfov(d, p.hfov[end])
    seen = lim and d.hfov < 360 and optics.vertical_limits(height, Settings().target_h, lim[0], optics.device_vfov(d))
    return seen[1] if seen and math.isfinite(seen[1]) else None


def drawing(p: products.Product, norm: str, colors: dict) -> QImage:
    """Sichtbereich von oben bei weitestem und engstem Winkel, daneben der Neigebereich von der Seite."""
    img = QImage(W * 2, H * 2, QImage.Format.Format_ARGB32_Premultiplied)
    img.setDevicePixelRatio(2)
    img.fill(Qt.GlobalColor.transparent)
    q = QPainter(img)
    try:
        q.setRenderHint(QPainter.RenderHint.Antialiasing)
        q.setFont(theme.font(12))
        text, muted = QColor(colors["text"]), QColor(colors["muted"])
        zoom = p.hfov[0] != p.hfov[1]
        views = [("Weit" if zoom else "Sichtbereich", p.hfov[0])] + ([("Eng", p.hfov[1])] if zoom else [])
        cell = W / 3
        for i, (name, a) in enumerate(views):
            _top(q, p, norm, QRectF(i * cell, 0, cell - 12, H), name, a, text, muted)
        mounts = [("Neigen an der Decke", "decke"), ("an der Wand", "wand")] if p.spec.tilt_ref == "lot" else [("Neigen", "")]
        for i, (name, mount) in enumerate(mounts):
            _side(q, p, QRectF(2 * cell, i * H / len(mounts), cell, H / len(mounts)), name, limits.tilt_for(p, mount), text, muted, QColor(colors["accent"]))
    finally:
        q.end()
    return img


def _top(q, p, norm, r: QRectF, name, angle, text, muted):
    q.setPen(text)
    q.drawText(r, Qt.AlignmentFlag.AlignTop | Qt.AlignmentFlag.AlignLeft, f"{name}: {_deg(angle)}" + (f", je Sensor ({p.heads})" if p.heads > 1 else ""))
    far = max(products.reach(p, v.px_m, angle) for v in catalog.levels(norm))
    area = r.adjusted(4, 24, -4, -22)
    if angle > 180:
        at, size = area.center(), min(area.width(), area.height()) / 2
    else:
        at = QPointF(area.center().x(), area.bottom())
        size = min(area.height(), area.width() / 2 / max(math.sin(math.radians(min(angle, 180) / 2)), 0.01))
    for v in catalog.levels(norm):
        k = size * products.reach(p, v.px_m, angle) / far if far else 0
        c = QColor(v.color)
        c.setAlpha(200)
        q.setPen(Qt.PenStyle.NoPen)
        q.setBrush(c)
        q.drawPie(QRectF(at.x() - k, at.y() - k, 2 * k, 2 * k), round((90 - angle / 2) * 16), round(angle * 16))
    q.setBrush(text)
    q.drawEllipse(at, 3, 3)
    q.setPen(muted)
    q.drawText(r, Qt.AlignmentFlag.AlignBottom | Qt.AlignmentFlag.AlignHCenter, f"bis {num(far, 0)} m")


def _side(q, p, r: QRectF, name, lim, text, muted, accent):
    q.setPen(text)
    q.drawText(r, Qt.AlignmentFlag.AlignTop | Qt.AlignmentFlag.AlignLeft, name)
    if not lim or p.spec.tilt_ref == "fest":
        q.setPen(muted)
        q.drawText(r.adjusted(0, 20, 0, 0), int(Qt.AlignmentFlag.AlignTop) | int(Qt.TextFlag.TextWordWrap),
                   "nicht verstellbar, blickt senkrecht zur Montagefläche" if p.spec.tilt_ref == "fest" else "kein nutzbarer Bereich im Datenblatt")
        return
    up = max(-lim[0], 0)
    size = min(r.width() - 70, (r.height() - 36) / (1 + math.sin(math.radians(min(up, 90)))))
    at = QPointF(r.left() + 10, r.bottom() - 12 - size)
    fill = QColor(accent)
    fill.setAlpha(70)
    q.setPen(QPen(accent, 1.4))
    q.setBrush(fill)
    q.drawPie(QRectF(at.x() - size, at.y() - size, 2 * size, 2 * size), round(-lim[1] * 16), round((lim[1] - lim[0]) * 16))
    q.setPen(QPen(muted, 1, Qt.PenStyle.DashLine))
    q.drawLine(at, at + QPointF(size + 12, 0))
    q.setPen(text)
    q.setBrush(text)
    q.drawEllipse(at, 3, 3)
    for a in lim:
        end = at + QPointF(math.cos(math.radians(a)), math.sin(math.radians(a))) * size
        beside = abs(a) < 45  # steile Winkel stehen neben der Kante, sonst läge der Bogen unter der Schrift
        edge = at.x() + math.sqrt(max(size ** 2 - max(abs(end.y() - at.y()) - 14, 0) ** 2, 0))
        q.drawText(QRectF(end.x() + 6, end.y() - 9, 60, 18) if beside else QRectF(edge + 5, end.y() - (12 if a > 0 else 6), 60, 18),
                   Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft, _deg(a).replace("-", "−"))


def effect(p: products.Product, norm: str) -> list[str]:
    """Wirkung von Zoom und Neigung in Sätzen."""
    out = []
    lv = next((v for v in catalog.levels(norm) if v.px_m >= 125), catalog.levels(norm)[-1])
    wide, tele = (products.reach(p, lv.px_m, a) for a in p.hfov)
    if p.hfov[0] == p.hfov[1]:
        out.append("Der Öffnungswinkel ist fest. Mehr Reichweite gibt es nur mit einem anderen Modell oder näher am Ziel."
                   if p.spec.tilt_ref != "fest" else "Die Kamera sieht rundum. Ausschnitte entstehen digital und haben keine höhere Pixeldichte.")
    else:
        out.append(f"Weit ({_deg(p.hfov[0])}) reicht die Stufe {lv.name} bis {num(wide, 0)} m, eng ({_deg(p.hfov[1])}) bis {num(tele, 0)} m. Der Bereich wird dabei schmaler.")
    if p.form == "ptz":
        out.append("Der Plan zeigt den eingestellten Ausschnitt und den Bereich, der durch Schwenken und Neigen erreichbar ist. Beides gleichzeitig sieht die Kamera nicht.")
    elif p.spec.zoom == "betrieb":
        out.append("Der Zoom lässt sich auch später im Betrieb ändern. Der Plan gilt für die eingestellte Brennweite.")
    if p.traits.remote != "-":
        out.append("Der Blick lässt sich nach der Montage aus der Ferne nachstellen, ohne Leiter.")
    if p.spec.tilt_ref == "lot":
        h = products.create(p, 0, 0).height
        rows = [(a, far_limit(p, "decke", i, h)) for i, a in enumerate(p.hfov)]
        rows = [x for x in dict.fromkeys(rows) if x[1] is not None and x[1] < products.reach(p, catalog.levels(norm)[0].px_m, x[0])]
        if rows:
            out.append(f"An der Decke in {num(h)} m Höhe lässt sich die Kamera nicht flach genug stellen: Gesichter sind "
                       + " und ".join(f"bei {_deg(a)} nur bis {num(m, 0)} m" for a, m in rows) + " im Bild. An der Wand gilt das nicht.")
    return out


def html(p: products.Product, norm: str, colors: dict) -> str:
    s, t = p.spec, p.traits
    esc = lambda v: escape(str(v)).replace("\n", "<br>")

    def table(rows):
        return '<table width="100%" cellspacing="0" cellpadding="4">' + "".join(
            f'<tr><td width="24%" style="color:{colors["muted"]}">{esc(r[0])}</td>' + "".join(f"<td>{c}</td>" for c in r[1:]) + "</tr>" for r in rows if r[1]) + "</table>"
    head = lambda x: f'<h3 style="margin-top:14px;margin-bottom:2px">{x}</h3>'
    zoom = p.hfov[0] != p.hfov[1]
    span = lambda v, unit: _trim(v[0]) + (" bis " + _trim(v[1]) if v[0] != v[1] else "") + unit
    lv = [(v, *(products.reach(p, v.px_m, a) for a in p.hfov)) for v in reversed(catalog.levels(norm))]
    reach = '<table width="100%" cellspacing="0" cellpadding="3"><tr>' + "".join(
        f'<td style="color:{colors["muted"]}">{x}</td>' for x in ["Zone", "mindestens", *([f"weit, {_deg(p.hfov[0])}", f"eng, {_deg(p.hfov[1])}"] if zoom else ["bis"])]) + "</tr>" + "".join(
        f'<tr><td><span style="color:{v.color}">■</span> {esc(v.name)}</td><td>{num(v.px_m, 0 if v.px_m % 1 == 0 else 1)} px/m</td><td>{_far(a)}</td>'
        + (f"<td>{_far(b)}</td>" if zoom else "") + "</tr>" for v, a, b in lv) + "</table>"
    abil = "".join(f'<tr><td width="24%" style="color:{colors["muted"]}">{esc(a)}</td><td width="42%">{esc(b)}</td><td>{esc(c)}</td></tr>' for a, b, c in limits.abilities(p))
    sound = {"ja": "Mikrofon eingebaut", "optional": "Mikrofon als eigene Variante", "akustik": "Akustiksensor für Analysen, kein Mikrofon im Datenblatt"}.get(t.mic)
    return f"""<h2 style="margin-bottom:0">{esc(p.name)}</h2>
<p style="color:{colors["muted"]};margin-top:2px">{esc(products.FORMS[p.form])}, {"außen" if p.outdoor else "innen"}, Produktlinie {p.line}: {esc(products.LINES[p.line][0])}</p>
{head("Was sich verstellen lässt")}<table width="100%" cellspacing="0" cellpadding="4">{abil}</table>
<p><img src="sicht" width="{W}" height="{H}"></p>
{head("Wirkung auf den Sichtbereich")}<ul style="margin-top:2px">{"".join(f"<li>{esc(x)}</li>" for x in effect(p, norm))}</ul>
{reach}
<p style="color:{colors["muted"]};margin-top:2px">Entfernung am Boden bei üblicher Montagehöhe, nach der Pixeldichte gerechnet. Neigung und Hindernisse zeigt der Plan.</p>
{head("Bild")}{table([
    ("Auflösung", (f"{p.heads} × " if p.heads > 1 else "") + f"{p.res[0]} × {p.res[1]} Pixel, Sensor {esc(p.sensor.replace(chr(34), ' Zoll').replace('.', ','))}"),
    ("Brennweite", span(p.focal, " mm")),
    ("Winkel waagerecht", ("360° (Deckenansicht)" if p.hfov[0] >= 360 else span(p.hfov, "°"))),
    ("Winkel senkrecht", span(s.vfov, "°") if s.vfov else "im Datenblatt nicht für diese Auflösung genannt, aus dem Seitenverhältnis gerechnet"),
    ("Bildrate", f"bis {s.fps} Bilder je Sekunde, je nach Auflösung und WDR weniger" if s.fps else ""),
    ("Kompression", ", ".join(s.codecs)),
    ("Hochformat", "ja (Corridor Format)" if s.corridor else ""),
    ("Schärfe", f"ab {_trim(s.focus_m)} m Abstand" if s.focus_m else ""),
    ("Infrarot", "nicht eingebaut" if p.ir == 0 else "eingebaut, Reichweite nicht genannt" if p.ir is None else f"bis {num(p.ir, 0)} m, je nach Szene"),
])}
{head("Gerät")}{table([
    ("Schwenktempo", f"bis {s.speed[0]}°/s schwenken, {s.speed[1]}°/s neigen" if s.speed else ""),
    ("Ton", sound or ("Audioeingang oder gekoppeltes Audiogerät" if s.audio else "nicht möglich")),
    ("Strom", (f"PoE-Klasse {p.poe_class}" if p.poe_class else "eigenes Netzteil") + (f", höchstens {_trim(s.max_w)} W" if s.max_w else "")),
    ("Schutz", ", ".join([*t.ip, *([f"IK{t.ik:02d}"] if t.ik else [])])),
    ("Temperatur", f"{t.temp[0]} bis {t.temp[1]} °C".replace("-", "−") if t.temp else ""),
    ("Gewicht", f"{_trim(s.weight_g / 1000)} kg" if s.weight_g else ""),
    ("Ausstattung", ", ".join(FLAGS[f] for f in FLAGS if f in t.flags)),
])}
<p style="color:{colors["muted"]}">Zusammenfassung von BuildWatch nach dem Axis-Datenblatt, Stand 27.12.2026. Vor der Bestellung prüfen:
<a style="color:{colors["accent"]}" href="{p.url}">{esc(p.model)} bei axis.com</a></p>"""


def document(p: products.Product, norm: str, colors: dict, parent=None) -> QTextDocument:
    doc = QTextDocument(parent)
    doc.setDefaultFont(theme.font(14))
    doc.setDocumentMargin(4)
    if isinstance(p, alarm.Model):
        doc.setHtml(makersheet.html(p, colors))
    else:
        doc.addResource(QTextDocument.ResourceType.ImageResource, QUrl("sicht"), drawing(p, norm, colors))
        doc.setHtml(html(p, norm, colors))
    doc.setMetaInformation(QTextDocument.MetaInformation.DocumentTitle, f"Datenblatt {p.name}")
    return doc


def write_pdf(p: products.Product, norm: str, path: str) -> bool:
    w = QPdfWriter(path)
    w.setTitle(f"Datenblatt {p.name}")
    w.setCreator("BuildWatch")
    w.setPageLayout(QPageLayout(QPageSize(QPageSize.PageSizeId.A4), QPageLayout.Orientation.Portrait, QMarginsF(15, 12, 15, 12), QPageLayout.Unit.Millimeter))
    w.setResolution(96 * 4)
    doc = document(p, norm, theme.LIGHT)
    q = QPainter()
    if not q.begin(w):
        return False
    try:
        page = w.pageLayout().paintRectPixels(w.resolution())
        k = page.width() / (W + 24)
        view = QRectF(0, 0, page.width() / k, page.height() / k)
        doc.setPageSize(view.size())
        for i in range(doc.pageCount()):
            if i:
                w.newPage()
            q.save()
            q.scale(k, k)
            q.translate(0, -i * view.height())
            doc.drawContents(q, view.translated(0, i * view.height()))
            q.restore()
    finally:
        q.end()
    return True


class DataSheet(QDialog):
    def __init__(self, parent, p: products.Product, norm: str):
        super().__init__(parent)
        self.product, self.norm = p, norm
        self.setWindowTitle(f"Datenblatt {p.name}")
        self.resize(W + 90, 620 if isinstance(p, alarm.Model) else 780)
        self.view = QTextBrowser()
        self.view.setAccessibleName(f"Datenblatt {p.name}")
        self.view.setOpenExternalLinks(True)
        fixed_scroll(self.view)
        self.view.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        dark = self.palette().color(QPalette.ColorRole.Window).lightness() < 128
        self.view.setDocument(document(p, norm, theme.DARK if dark else theme.LIGHT, self.view))
        bb = QDialogButtonBox(QDialogButtonBox.StandardButton.Close)
        bb.button(QDialogButtonBox.StandardButton.Close).setText("Schließen")
        bb.addButton(button("Als PDF speichern …", self.save), QDialogButtonBox.ButtonRole.ActionRole)
        bb.rejected.connect(self.reject)
        box = QVBoxLayout(self)
        box.setContentsMargins(16, 16, 16, 16)
        box.setSpacing(8)
        box.addWidget(self.view, 1)
        box.addWidget(bb)

    def save(self):
        path, _ = QFileDialog.getSaveFileName(self, "Datenblatt speichern", f"Datenblatt {self.product.name}.pdf", "PDF (*.pdf)")
        if path and not write_pdf(self.product, self.norm, path if path.lower().endswith(".pdf") else path + ".pdf"):
            QMessageBox.warning(self, "Datenblatt", "Die Datei lässt sich nicht schreiben.")


def show(parent, p: products.Product, norm: str) -> None:
    dlg = DataSheet(parent, p, norm)
    dlg.exec()
    dlg.deleteLater()
