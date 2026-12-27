"""Ausgabe: PDF, PNG, CSV."""
from __future__ import annotations

import csv
import io
from dataclasses import replace
from datetime import date

from PySide6.QtCore import QMarginsF, QPointF, QRectF, QSizeF, Qt
from PySide6.QtGui import QColor, QFont, QImage, QPageLayout, QPageSize, QPainter, QPdfWriter, QPen

from .. import APP_NAME, __version__, calc, catalog, floors, layers, notes, products, racks
from ..model import floors_of
from . import icons, render
from .doc import Doc
from .inspector import zone_text
from .render import num
from .theme import font

PT = 0.0254 / 72  # Meter je Punkt
RATIOS = (10, 20, 25, 50, 75, 100, 125, 150, 200, 250, 300, 400, 500, 750, 1000, 1500, 2000, 2500, 5000)
INK, MUTED, LINE = QColor("#1A2A37"), QColor("#566874"), QColor("#C4D0D7")


def note_rows(items) -> tuple[list[str], list[list[str]]]:
    return ["Nr.", "Bezug", "Plan", "Notiz"], [[str(x.nr), x.ref, x.place, x.text] for x in items]


def shown_notes(doc: Doc, opt, sheet=None) -> list:
    """Notizen, deren Nummer im Plan steht."""
    if not opt.notes:
        return []
    ids = set()
    for s in doc.project.sheets if sheet is None else [sheet]:
        v = layers.visible(s, opt.floor) if opt.hidden else s
        there = {d.id for d in v.devices}
        ids |= {e.id for e in (*v.notes, *(d for d in v.devices if d.rack in ("", *there) and render._shown(racks.host(s, d), opt)))
                if sheet is None or opt.floor is None or opt.floor in floors_of(e) or opt.others}
    return [x for x in notes.items(doc.project) if x.id in ids]


def device_rows(doc: Doc) -> tuple[list[str], list[list[str]]]:
    head = ["Kennzeichen", "Gerät", "Produkt", "Plan", "Höhe ab Boden (m)", "Über Gelände (m)", "Ausrichtung (°)", "Winkel (°)", "Reichweite (m)",
            "Auflösung", "PoE (W)", "Preis (€)", "Notiz"]
    rows = []
    for s in doc.project.sheets:
        covs = doc.coverages(s)
        for d in sorted(s.devices, key=lambda d: d.name):
            t = catalog.get(d.type)
            area, cam, cov = t.coverage != "none", t.coverage == "camera", covs.get(d.id)
            rows.append([d.name, t.label, d.product, s.place(d), "" if d.rack else num(d.height, 2), num(floors.base(s, d.floor) + d.height, 2) if s.floors and not d.rack else "", num(d.bearing, 0) if area else "",
                         num(d.hfov, 0) if area else "", num(cov.far) if cov else "",
                         f"{d.res_w} × {d.res_h}" if cam else "", num(d.poe_w) if d.poe_w else "",
                         num(d.price, 2) if d.price else "", d.note.replace("\n", " ")])
    return head, rows


def cable_rows(doc: Doc) -> tuple[list[str], list[list[str]]]:
    rows = []
    names = racks.labels(doc.project)
    for s in doc.project.sheets:
        for c in s.cables:
            n = calc.cable_length(s, c, doc.project.settings.cable_reserve)
            rows.append([c.name, catalog.CABLES.get(c.kind, (c.kind,))[0], names.get(c.start, ""), names.get(c.end, ""), s.place(c), num(n) if n is not None else "kein Maßstab"])
    return ["Kabel", "Art", "Von", "Nach", "Plan", "Länge mit Reserve (m)"], rows


def _safe(v: str) -> str:
    """Tabellenprogramme führen Zellen mit diesen Anfängen als Formel aus."""
    return "'" + v if v[:1] in ("=", "+", "@") or (v[:1] == "-" and not v[1:2].isdigit()) else v


def csv_text(doc: Doc) -> str:
    out = io.StringIO()
    w = csv.writer(out, delimiter=";", lineterminator="\r\n")
    free = [x for x in notes.items(doc.project) if not x.device]
    for head, rows in (device_rows(doc), cable_rows(doc), note_rows(free)):
        if rows:
            w.writerow(head)
            w.writerows([_safe(v) for v in r] for r in rows)
            w.writerow([])
    return "\ufeff" + out.getvalue()


def write_csv(doc: Doc, path: str) -> None:
    with open(path, "w", encoding="utf-8", newline="") as f:
        f.write(csv_text(doc))


def sheet_image(doc: Doc, sheet, opt, width: int | None = None, how: str | None = None) -> QImage:
    """`how`: Art der Notizen. None nimmt die Vorgabe des Projekts und hängt die Notizliste unter den Plan."""
    w = width or max(min(sheet.width, 6000), 2400)
    k = w / sheet.width
    s = max(w / 1800, 1)  # Symbole so groß wie auf einem 1800 Punkte breiten Bildschirm
    height = max(int(sheet.height * k), 1)
    listed = shown_notes(doc, opt, sheet) if how is None and notes.mode(doc.project) == notes.LISTE else []
    rows, below = _note_lines(listed, w, s)
    img = QImage(w, height + below, QImage.Format.Format_RGB32)
    img.fill(0xFFFFFFFF)
    p = QPainter(img)
    p.setClipRect(0, 0, w, height)
    p.save()
    p.scale(k, k)
    render.paint_sheet(p, sheet, doc.project.settings, doc.coverages(sheet), s / k, doc.background(sheet), opt,
                       zones=doc.analyse(sheet), marks=(how or notes.mode(doc.project), notes.numbers(doc.project)))
    p.restore()
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    if sheet.m_per_px:
        p.fillRect(QRectF(10 * s, height - 46 * s, 178 * s, 36 * s), QColor(255, 255, 255, 225))
        render.draw_scale_bar(p, 20 * s, height - 17 * s, 150 * s, sheet.m_per_px / k, s=s)
    if sheet.attribution:
        p.setFont(font(11 * s))
        r = QRectF(img.width() * 0.3, height - 24 * s, img.width() * 0.7 - 8 * s, 20 * s)
        p.setPen(QColor("white"))
        p.drawText(r.translated(s, s), Qt.AlignmentFlag.AlignRight, sheet.attribution)
        p.setPen(INK)
        p.drawText(r, Qt.AlignmentFlag.AlignRight, sheet.attribution)
    p.setClipping(False)
    y = height + 16 * s
    for x, h in rows:
        render.badge(p, 30 * s, y + 10 * s, str(x.nr), s)
        p.setPen(INK)
        p.setFont(font(14 * s))
        p.drawText(QRectF(60 * s, y, w - 80 * s, h), int(NOTE_FLAGS), f"{x.ref}: {x.text}")
        y += h + 8 * s
    p.end()
    return img


NOTE_FLAGS = Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignTop | Qt.TextFlag.TextWordWrap


def _note_lines(items, w: int, s: float) -> tuple[list, int]:
    """Zeilen unter dem Bild mit ihrer Höhe und die Höhe zusammen."""
    probe = QImage(1, 1, QImage.Format.Format_RGB32)
    p = QPainter(probe)
    p.setFont(font(14 * s))
    rows = [(x, max(p.boundingRect(QRectF(0, 0, w - 80 * s, 1e6), int(NOTE_FLAGS), f"{x.ref}: {x.text}").height(), 20 * s)) for x in items]
    p.end()
    return rows, int(sum(h + 8 * s for _, h in rows) + 24 * s) if rows else 0


class Page:
    """Eine Seite in Punkten (1/72 Zoll) auf einem beliebigen Painter."""

    def __init__(self, doc: Doc, p: QPainter, w: float, h: float, page: str = "1"):
        self.doc, self.p, self.W, self.H, self.page = doc, p, w, h, page

    def text(self, r: QRectF, t: str, px=9.0, color=INK, weight=QFont.Weight.Medium, flags=Qt.AlignmentFlag.AlignLeft):
        self.p.save()
        self.p.scale(0.1, 0.1)  # feinere Schriftgrößen als ganze Punkte
        self.p.setFont(font(px * 10, weight))
        self.p.setPen(color)
        big = QRectF(r.x() * 10, r.y() * 10, r.width() * 10, r.height() * 10)
        self.p.drawText(big, int(flags | Qt.TextFlag.TextWordWrap), t)
        used = self.p.boundingRect(big, int(flags | Qt.TextFlag.TextWordWrap), t).height() / 10
        self.p.restore()
        return used

    def line(self, x0, y0, x1, y1, color=LINE, w=0.6):
        self.p.setPen(QPen(color, w))
        self.p.drawLine(QPointF(x0, y0), QPointF(x1, y1))

    def title_block(self, sheet_name: str, extra: str = ""):
        """Plankopf rechts unten, wie auf einer Bauzeichnung."""
        pr = self.doc.project
        w, h = 214, 104
        x, y = self.W - 24 - w, self.H - 24 - h
        self.p.setBrush(QColor("white"))
        self.p.setPen(QPen(INK, 0.9))
        self.p.drawRect(QRectF(x, y, w, h))
        self.text(QRectF(x + 8, y + 6, w - 16, 18), pr.name, 12.5, weight=QFont.Weight.DemiBold)
        self.text(QRectF(x + 8, y + 23, w - 16, 26), "\n".join(v for v in (pr.customer, pr.address) if v), 8.5, MUTED)
        self.line(x, y + 52, x + w, y + 52, INK)
        self.line(x + w * 0.62, y + 52, x + w * 0.62, y + h, INK)
        self.line(x, y + 78, x + w, y + 78, INK)
        for cx, cy, cw, t, v in ((0, 52, 0.62, "Plan" + (f", Stand {pr.revisions[-1].index}" if pr.revisions else ""), sheet_name), (0.62, 52, 0.38, "Datum", date.today().strftime("%d.%m.%Y")),
                                 (0, 78, 0.62, "Bearbeitet von", pr.author or "–"), (0.62, 78, 0.38, "Blatt / Maßstab", f"{self.page}{', ' + extra if extra else ''}")):
            self.text(QRectF(x + w * cx + 8, y + cy + 3, w * cw - 12, 9), t, 6.5, MUTED)
            self.text(QRectF(x + w * cx + 8, y + cy + 11, w * cw - 12, 13), v, 9.5)
        return x, y

    def plan(self, sheet, opt, floor=None, how: str | None = None):
        """Planblatt. `floor` None zeigt alle Geschosse zusammen, `how` ist die Art der Notizen."""
        how = how or notes.mode(self.doc.project)
        opt = replace(opt, floor=floor, others=floor is None)
        part = layers.visible(sheet, floor) if opt.hidden else sheet
        part = part if floor is None else part.on_floor(floor)
        p, st = self.p, self.doc.project.settings
        side = 214
        area = QRectF(24, 24, self.W - 48 - side - 14, self.H - 48)
        k = min(area.width() / sheet.width, area.height() / sheet.height)
        if sheet.m_per_px:  # auf einen üblichen Maßstab runden, damit sich im Ausdruck messen lässt
            fit = sheet.m_per_px / k / PT
            ratio = next((r for r in RATIOS if r >= fit * 0.999), None)
            if ratio:
                k = sheet.m_per_px / (ratio * PT)
        w, h = sheet.width * k, sheet.height * k
        x, y = area.x() + (area.width() - w) / 2, area.y() + (area.height() - h) / 2
        p.save()
        p.setClipRect(QRectF(x, y, w, h))
        p.translate(x, y)
        p.scale(k, k)
        zones = self.doc.analyse(sheet)
        render.paint_sheet(p, sheet, st, self.doc.coverages(sheet), 0.62 / k, self.doc.background(sheet), opt, zones=zones,
                           marks=(how, notes.numbers(self.doc.project)))
        p.restore()
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.setPen(QPen(INK, 0.9))
        p.drawRect(QRectF(x, y, w, h))
        extra = ""
        if sheet.m_per_px:
            p.fillRect(QRectF(x + 6, y + h - 32, 124, 26), QColor(255, 255, 255, 225))
            render.draw_scale_bar(p, x + 12, y + h - 11, 110, sheet.m_per_px / k, s=0.75)
            extra = f"1:{sheet.m_per_px / k / PT:.0f}"
        if sheet.attribution:
            self.text(QRectF(x + w - 420, y + h - 12, 416, 10), sheet.attribution, 6.5, INK, flags=Qt.AlignmentFlag.AlignRight)
        lx, bottom = self.W - 24 - side, self.title_block(sheet.title(floor), extra)[1]
        ly = 24.0

        def section(t):
            nonlocal ly
            self.text(QRectF(lx, ly, side, 14), t, 10.5, weight=QFont.Weight.DemiBold)
            ly += 17
        cams = [d for d in part.devices if catalog.get(d.type).coverage == "camera"]
        if cams:
            section("Bildqualität nach " + catalog.NORMS[st.norm][0] if st.norm in catalog.NORMS else "Bildqualität")
            for lev in reversed([v for v in catalog.levels(st.norm) if v.px_m not in st.hidden_levels]):
                c = QColor(lev.color)
                p.setPen(QPen(c, 0.8))
                c.setAlpha(110)
                p.setBrush(c)
                p.drawRect(QRectF(lx, ly + 1, 12, 9))
                self.text(QRectF(lx + 18, ly - 0.5, side - 18, 12), f"{lev.name}, ab {num(lev.px_m, 0 if lev.px_m % 1 == 0 else 1)} px/m", 8.2)
                ly += 13
            if gone := catalog.hidden(st):
                text = "Nicht gezeichnet: " + ", ".join(v.name.split(" (")[0] for v in reversed(gone)) + "."
                h = 11 * (1 + len(text) // 62)
                self.text(QRectF(lx, ly + 2, side, h), text, 7.5, MUTED)
                ly += h + 2
            self.text(QRectF(lx, ly + 2, side, 22), f"Bewertet in {num(st.target_h, 2)} m über dem Boden{" des Geschosses" if sheet.floors else ""}, {'bei Nacht mit IR' if st.night else 'bei Tag'}.", 7.5, MUTED)
            ly += 24
        kinds = {}
        for d in part.devices:
            if render._shown(d, opt):
                kinds[d.type] = kinds.get(d.type, 0) + 1
        if kinds:
            section("Geräte")
            for key, n in kinds.items():
                if ly > bottom - 20:
                    break
                p.save()
                p.translate(lx + 7, ly + 6)
                icons.draw_device(p, key, 12, 45)
                p.restore()
                self.text(QRectF(lx + 20, ly, side - 20, 12), f"{n} × {catalog.get(key).label}", 8.2)
                ly += 15
            ly += 8
        if how == notes.LISTE and ly < bottom - 30 and shown_notes(self.doc, opt, sheet):
            render.badge(p, lx + 7, ly + 6, "1", 0.62)
            self.text(QRectF(lx + 20, ly, side - 20, 12), "Notiz, Text im Anhang unter dieser Nummer", 8.2)
            ly += 22
        if part.zones and opt.zones and ly < bottom - 50:
            section("Zonen")
            for z, r in part.zone_pairs(zones):
                if floor is not None and r.floor != floor or r.floor not in floors_of(z):
                    continue
                if ly > bottom - 40:
                    break
                self.text(QRectF(lx, ly, side, 11), f"{z.name}, {sheet.floor_name(r.floor)}" if floor is None and z.also else z.name, 8.2, weight=QFont.Weight.DemiBold)
                used = self.text(QRectF(lx, ly + 10, side, 60), zone_text(self.doc, z, r, sheet), 7.4, MUTED if r.ok else QColor("#B3261E"))
                ly += 14 + used


class _Pdf(Page):
    """PDF-Datei im Querformat mit Plankopf."""

    def __init__(self, doc: Doc, path: str, size):
        self.w = QPdfWriter(path)
        self.w.setPageSize(QPageSize(size))
        self.w.setPageOrientation(QPageLayout.Orientation.Landscape)
        self.w.setPageMargins(QMarginsF(0, 0, 0, 0))
        self.w.setResolution(300)
        self.w.setTitle(doc.project.name)
        self.w.setCreator(f"{APP_NAME} {__version__}")
        p = QPainter()
        if not p.begin(self.w):
            raise OSError("Die PDF lässt sich an dieser Stelle nicht speichern.")
        self.k = 300 / 72
        p.scale(self.k, self.k)
        super().__init__(doc, p, self.w.width() / self.k, self.w.height() / self.k, 1)

    def new_page(self):
        self.w.newPage()
        self.page += 1

    def table(self, title: str, head: list[str], rows: list[list[str]], widths: list[float], y: float) -> float:
        total = self.W - 48
        sw = sum(widths)
        cols = [w / sw * total for w in widths]

        def header(y):
            self.text(QRectF(24, y, total, 18), title, 12.5, weight=QFont.Weight.DemiBold)
            y += 22
            x = 24
            for t, w in zip(head, cols):
                self.text(QRectF(x, y, w - 6, 11), t, 7.5, MUTED)
                x += w
            self.line(24, y + 12, 24 + total, y + 12, INK)
            return y + 16
        y = header(y)
        for r in rows:
            h = max(self._height(v, w - 6) for v, w in zip(r, cols)) + 5
            if y + h > self.H - 36:
                self.new_page()
                y = header(24)
            x = 24
            for v, w in zip(r, cols):
                self.text(QRectF(x, y, w - 6, h), v, 8.2)
                x += w
            y += h
            self.line(24, y - 2, 24 + total, y - 2)
        return y + 14

    def _height(self, t: str, w: float) -> float:
        self.p.save()
        self.p.scale(0.1, 0.1)
        self.p.setFont(font(82))
        h = self.p.boundingRect(QRectF(0, 0, w * 10, 9000), int(Qt.TextFlag.TextWordWrap), t or " ").height() / 10
        self.p.restore()
        return h


def write_pdf(doc: Doc, path: str, opt, size=QPageSize.PageSizeId.A3) -> None:
    pdf = _Pdf(doc, path, size)
    try:
        first = True
        for s in doc.project.sheets:
            for floor in s.views():
                if not first:
                    pdf.new_page()
                first = False
                pdf.plan(s, opt, floor)
        listed = shown_notes(doc, opt) if notes.mode(doc.project) == notes.LISTE else []
        if listed:
            pdf.new_page()
            pdf.table("Notizen zum Plan", *note_rows(listed), [5, 16, 22, 80], 24)
        head, rows = device_rows(doc)
        if rows:
            pdf.new_page()  # Notizen stehen schon im Plan oder in der Notizliste
            y = pdf.table("Geräteliste", head[:-1], [r[:-1] for r in rows], [9, 16, 18, 14, 10, 9, 9, 7, 9, 11, 6, 7], 24)
            ch, cr = cable_rows(doc)
            if cr:
                if y > pdf.H - 110:
                    pdf.new_page()
                    y = 24
                y = pdf.table("Kabelliste", ch, cr, [10, 14, 10, 10, 12, 10], y)
            facts = summary_rows(doc)
            if y > pdf.H - 60 - 15 * len(facts):
                pdf.new_page()
                y = 24
            pdf.table("Technik", ["Kennzahl", "Wert"], facts, [14, 32], y)
    finally:
        pdf.p.end()


def summary_rows(doc: Doc) -> list[list[str]]:
    s, st = calc.summary(doc.project), doc.project.settings
    rows = [["Kameras", str(s.cameras)], ["Weitere Geräte", str(sum(s.counts.values()) - s.cameras)]]
    if s.cameras:
        days = f"{st.retention_days:g}".replace(".", ",")
        rows += [["Datenrate gesamt", f"{num(s.bitrate)} Mbit/s, Richtwert"],
                 [f"Speicherbedarf für {days} Tage", f"{num(s.storage_tb, 2)} TB, Richtwert"]]
    if s.poe_w:
        rows.append(["PoE-Leistung", f"{num(s.poe_w, 0)} W" + (f" von {num(s.poe_budget, 0)} W Budget" if s.poe_budget else ", noch kein Switch mit Budget geplant")
                     + ("" if s.poe_ok or not s.poe_budget else ". Budget überschritten")])
    for k, n in s.cable_m.items():
        rows.append([catalog.CABLES.get(k, (k,))[0], f"{num(n, 0)} m mit {st.cable_reserve:g} % Reserve"])
    if s.price:
        rows.append(["Gerätekosten", f"{s.price:,.2f} €".replace(",", "X").replace(".", ",").replace("X", ".")])
    return rows
