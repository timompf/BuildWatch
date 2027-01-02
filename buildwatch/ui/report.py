"""Ausgabe: PDF, PNG, CSV."""
from __future__ import annotations

import csv
import io
import math
import re
from dataclasses import dataclass, replace
from datetime import date
from pathlib import Path

from PySide6.QtCore import QBuffer, QIODevice, QMarginsF, QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QFont, QImage, QPageLayout, QPageSize, QPainter, QPdfWriter, QPen

from .. import APP_NAME, __version__, calc, catalog, floors, heads, layers, notes, plansets, products, racks
from ..model import PrintSet, floors_of
from . import icons, render
from .doc import Doc
from .inspector import zone_text
from .render import num
from .theme import font

PT = 0.0254 / 72  # Meter je Punkt
EDGE, SIDE, OVERLAP = 24, 214, 28.35  # Blattrand, Spalte neben dem Plan, Überlappung zerteilter Pläne (10 mm)
GAP, FOOT = 14, 226  # Abstand zur Legende, im Hochformat steht sie in dieser Höhe unter dem Plan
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


def _each(d, field: str) -> str:
    """Wert des Geräts, bei einzeln eingestellten Sensoren alle der Reihe nach."""
    return " / ".join(num(getattr(v, field), 0) for v in (heads.views(d) if heads.mixed(d) else [d]))


def device_rows(doc: Doc) -> tuple[list[str], list[list[str]]]:
    head = ["Kennzeichen", "Gerät", "Produkt", "Plan", "Höhe ab Boden (m)", "Über Gelände (m)", "Ausrichtung (°)", "Winkel (°)", "Reichweite (m)",
            "Auflösung", "PoE (W)", "Preis (€)", "Notiz"]
    rows = []
    for s in doc.project.sheets:
        covs = doc.coverages(s)
        for d in sorted(s.devices, key=lambda d: d.name):
            t = catalog.get(d.type)
            area, cam, cov = t.coverage != "none", t.coverage == "camera", covs.get(d.id)
            rows.append([d.name, t.label, d.product, s.place(d), "" if d.rack else num(d.height, 2), num(floors.base(s, d.floor) + d.height, 2) if s.floors and not d.rack else "", _each(d, "bearing") if area else "",
                         _each(d, "hfov") if area else "", num(cov.far) if cov else "",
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
    if sheet.shown_attribution:
        p.setFont(font(11 * s))
        r = QRectF(img.width() * 0.3, height - 24 * s, img.width() * 0.7 - 8 * s, 20 * s)
        p.setPen(QColor("white"))
        p.drawText(r.translated(s, s), Qt.AlignmentFlag.AlignRight, sheet.shown_attribution)
        p.setPen(INK)
        p.drawText(r, Qt.AlignmentFlag.AlignRight, sheet.shown_attribution)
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


def kind_options(kind: str, opt: render.Options) -> render.Options:
    """Was eine Planart zeichnet. Der Gesamtplan folgt dem Bildschirm."""
    if kind == "all":
        return opt
    groups = {"video": frozenset({"video"}), "zones": frozenset({"video"}), "alarm": plansets.ALARM}.get(kind)
    zones = kind == "zones"
    return replace(opt, groups=groups, coverage=kind in ("video", "zones", "alarm"), zones=zones, zone_labels=zones, gaps=zones,
                   cables=kind == "cables", obstacles=True, labels=True, other=True, hidden_ids=set())


def paper_size(paper: str, wide: bool) -> tuple[float, float]:
    r = QPageSize(QPageSize.PageSizeId[paper]).sizePoints()
    return (r.height(), r.width()) if wide else (r.width(), r.height())


def room(w: float, h: float) -> tuple[float, float]:
    """Platz für den Plan auf einem Blatt."""
    return (w - 2 * EDGE - SIDE - GAP, h - 2 * EDGE) if w > h else (w - 2 * EDGE, h - 2 * EDGE - FOOT - GAP)


def _scale(sheet, w: float, h: float, ratio: int = 0) -> float:
    """Punkte je Bildpixel, möglichst in einem üblichen Maßstab, damit sich im Ausdruck messen lässt."""
    rw, rh = room(w, h)
    k = min(rw / sheet.width, rh / sheet.height)
    if not sheet.m_per_px:
        return k
    if not ratio:
        ratio = next((r for r in plansets.RATIOS if r >= sheet.m_per_px / k / PT * 0.999), None)
    return sheet.m_per_px / (ratio * PT) if ratio else k


def _parts(sheet, k: float, w: float, h: float) -> list:
    return plansets.tiles(sheet.width * k, sheet.height * k, *room(w, h), OVERLAP)


def fit(sheet, paper: str, orient: str, ratio: int = 0) -> tuple[bool, float]:
    """Querformat ja oder nein und Punkte je Bildpixel. `auto` nimmt den größeren Plan, bei festem Maßstab weniger Teile, sonst die Lage des Plans."""
    found = []
    for wide in (True, False) if orient == "auto" else (orient == "quer",):
        size = paper_size(paper, wide)
        k = _scale(sheet, *size, ratio)
        found.append((math.prod(plansets.grid(sheet.width * k, sheet.height * k, *room(*size), OVERLAP)), -k, wide != (sheet.width >= sheet.height), wide))
    _, k, _, wide = min(found)
    return wide, -k


@dataclass
class Shot:
    """Ein Planblatt der Ausgabe, bei zerteilten Plänen eines je Teil."""
    leaf: plansets.Leaf
    wide: bool
    tile: tuple[str, float, float]

    @property
    def title(self) -> str:
        kind = plansets.KINDS[self.leaf.kind]
        return f"{self.leaf.sheet.title(self.leaf.floor)}, {kind}" + (f", Teil {self.tile[0]}" if self.tile[0] else "")


    @property
    def short(self) -> str:
        """Das Wichtigste zuerst: Planart, Teil, Geschoss."""
        s, f = self.leaf.sheet, self.leaf.floor
        where = s.name if not s.floors else f"{'alle Geschosse' if f is None else s.floor_name(f)}, {s.name}"
        return plansets.KINDS[self.leaf.kind] + (f" {self.tile[0]}" if self.tile[0] else "") + f", {where}"


def shots(project, prints: PrintSet | None = None) -> list[Shot]:
    pr, out = prints or project.prints, []
    for leaf in plansets.leaves(project, pr):
        wide, k = fit(leaf.sheet, pr.paper, pr.orient, pr.ratio)
        size = paper_size(pr.paper, wide)
        if math.prod(plansets.grid(leaf.sheet.width * k, leaf.sheet.height * k, *room(*size), OVERLAP)) > plansets.LIMIT:
            raise OSError(f"„{leaf.sheet.name}“ ergibt mit 1:{pr.ratio} mehr als {plansets.LIMIT} Teile je Planblatt.")
        parts = _parts(leaf.sheet, k, *size) if pr.ratio else [("", 0.0, 0.0)]
        out += [Shot(leaf, wide, t) for t in parts]
    return out


def options(leaf: plansets.Leaf, opt: render.Options, pr: PrintSet) -> render.Options:
    return replace(kind_options(leaf.kind, opt), floor=leaf.floor, others=leaf.floor is None or pr.ghost, hidden=not pr.hidden)


class Page:
    """Eine Seite in Punkten (1/72 Zoll) auf einem beliebigen Painter."""

    def __init__(self, doc: Doc, p: QPainter, w: float, h: float, page: int = 1, total: int = 0):
        self.doc, self.p, self.W, self.H, self.page, self.total = doc, p, w, h, page, total
        self.annex = True  # der Ausgabe liegt eine Notizliste bei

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

    def fitted(self, r: QRectF, t: str, px: float):
        """Einzeilig, notfalls in kleinerer Schrift."""
        self.p.save()
        self.p.scale(0.1, 0.1)
        self.p.setFont(font(px * 10))
        w = self.p.fontMetrics().horizontalAdvance(t) / 10
        self.p.restore()
        self.text(r, t, max(px * min(1, r.width() / (w + 1)), 5))

    def title_block(self, sheet_name: str, extra: str = "", kind: str = "Plan"):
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
        for cx, cy, cw, t, v in ((0, 52, 0.62, kind + (f", Stand {pr.revisions[-1].index}" if pr.revisions else ""), sheet_name), (0.62, 52, 0.38, "Datum", date.today().strftime("%d.%m.%Y")),
                                 (0, 78, 0.62, "Bearbeitet von", pr.author or "–"), (0.62, 78, 0.38, "Blatt / Maßstab", f"{self.page}{f' von {self.total}' if self.total else ''}{', ' + extra if extra else ''}")):
            self.text(QRectF(x + w * cx + 8, y + cy + 3, w * cw - 12, 9), t, 6.5, MUTED)
            self.fitted(QRectF(x + w * cx + 8, y + cy + 11, w * cw - 12, 13), v, 9.5)
        return x, y

    def plan(self, sheet, opt, floor=None, how: str | None = None, kind: str = "all", ghost: bool = False, ratio: int = 0,
             tile: tuple[str, float, float] | None = None):
        """Planblatt. `floor` None zeigt alle Geschosse zusammen, `how` ist die Art der Notizen.

        `ghost` zeichnet die übrigen Geschosse blass dazu, `tile` nur diesen Teil des Plans.
        """
        how = how or notes.mode(self.doc.project)
        opt = replace(kind_options(kind, opt), floor=floor, others=floor is None or ghost)
        part = layers.visible(sheet, floor) if opt.hidden else sheet
        part = part if floor is None else part.on_floor(floor)
        p, st = self.p, self.doc.project.settings
        side = SIDE
        area = QRectF(EDGE, EDGE, *room(self.W, self.H))
        k = _scale(sheet, self.W, self.H, ratio)
        name, tx, ty = tile or ("", 0.0, 0.0)
        w, h = min(sheet.width * k - tx, area.width()), min(sheet.height * k - ty, area.height())
        x, y = (area.x(), area.y()) if name else (area.x() + (area.width() - w) / 2, area.y() + (area.height() - h) / 2)
        p.save()
        p.setClipRect(QRectF(x, y, w, h))
        p.translate(x - tx, y - ty)
        p.scale(k, k)
        zones = self.doc.analyse(sheet)
        render.paint_sheet(p, sheet, st, self.doc.coverages(sheet), 0.62 / k, self.doc.background(sheet), opt, zones=zones,
                           marks=(how, notes.numbers(self.doc.project)))
        p.restore()
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.setPen(QPen(INK, 0.9))
        p.drawRect(QRectF(x, y, w, h))
        if name:
            self.key_map(QRectF(x, y, w, h), sheet, k, name)
        extra = ""
        if sheet.m_per_px:
            p.fillRect(QRectF(x + 6, y + h - 32, 124, 26), QColor(255, 255, 255, 225))
            render.draw_scale_bar(p, x + 12, y + h - 11, 110, sheet.m_per_px / k, s=0.75)
            extra = f"1:{sheet.m_per_px / k / PT:.0f}"
        if sheet.shown_attribution:
            self.text(QRectF(x + w - 420, y + h - 12, 416, 10), sheet.shown_attribution, 6.5, INK, flags=Qt.AlignmentFlag.AlignRight)
        head = self.title_block(sheet.title(floor), extra, plansets.KINDS[kind] + (f", Teil {name}" if name else ""))[1]
        lx, ly, bottom = self.W - EDGE - side, float(EDGE), head
        more = []  # weitere Spalten im Hochformat, die letzte steht über dem Plankopf
        if self.W < self.H:
            n, top = int((self.W - 2 * EDGE + GAP) // (side + GAP)), self.H - EDGE - FOOT
            more = [(EDGE + i * (side + GAP), top, self.H - EDGE) for i in range(n - 1)] + [(lx, top, head)]
            lx, ly, bottom = more.pop(0)

        def space(need):
            """Reicht die Spalte noch? Sonst geht es in der nächsten weiter."""
            nonlocal lx, ly, bottom
            while ly > bottom - need and more:
                lx, ly, bottom = more.pop(0)
            return ly <= bottom - need

        def section(t):
            nonlocal ly
            self.text(QRectF(lx, ly, side, 14), t, 10.5, weight=QFont.Weight.DemiBold)
            ly += 17
        cams = [d for d in part.devices if catalog.get(d.type).coverage == "camera" and render._shown(d, opt)]
        if cams and opt.coverage:
            section("Bildqualität nach " + catalog.NORMS[st.norm][0] if st.norm in catalog.NORMS else "Bildqualität")
            for lev in reversed([v for v in catalog.levels(st.norm) if v.px_m not in st.hidden_levels]):
                c = QColor(lev.color)
                p.setPen(QPen(c, 0.8))
                c.setAlpha(110)
                p.setBrush(c)
                p.drawRect(QRectF(lx, ly + 1, 12, 9))
                self.text(QRectF(lx + 18, ly - 0.5, side - 18, 12), render.level_text(lev), 8.2)
                self.text(QRectF(lx + 18, ly + 10, side - 18, 10), lev.hint, 7.2, MUTED)
                ly += 21.5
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
        if kinds and space(40):
            section("Geräte")
            for key, n in kinds.items():
                if not space(20):
                    break
                p.save()
                p.translate(lx + 7, ly + 6)
                icons.draw_device(p, key, 12, 45)
                p.restore()
                self.text(QRectF(lx + 20, ly, side - 20, 12), f"{n} × {catalog.get(key).label}", 8.2)
                ly += 15
            ly += 8
        if how == notes.LISTE and shown_notes(self.doc, opt, sheet) and space(30):
            render.badge(p, lx + 7, ly + 6, "1", 0.62)
            self.text(QRectF(lx + 20, ly, side - 20, 12), "Notiz, Text im Anhang unter dieser Nummer" if self.annex else "Notiz mit Nummer", 8.2)
            ly += 22
        if kind == "cables" and part.cables and space(40):
            section("Kabel")
            for i, c in enumerate(part.cables):
                if not space(32 if i < len(part.cables) - 1 and not more else 14):
                    self.text(QRectF(lx, ly, side, 12), f"und {len(part.cables) - i} weitere, siehe Kabelliste", 7.5, MUTED)
                    break
                n = calc.cable_length(sheet, c, st.cable_reserve)
                self.text(QRectF(lx, ly, side - 50, 12), f"{c.name}, {catalog.CABLES.get(c.kind, (c.kind,))[0]}", 8.2)
                self.text(QRectF(lx + side - 50, ly, 50, 12), f"{num(n)} m" if n is not None else "–", 8.2, flags=Qt.AlignmentFlag.AlignRight)
                ly += 13
            ly += 8
        if part.zones and opt.zones and space(50):
            section("Zonen")
            pairs = [(z, r) for z, r in part.zone_pairs(zones) if (floor is None or r.floor == floor) and r.floor in floors_of(z)]
            for i, (z, r) in enumerate(pairs):
                if not space(40 if i == len(pairs) - 1 else 52):
                    n = len(pairs) - i
                    self.text(QRectF(lx, ly, side, 12), f"und {n} weitere Zone{'n' if n > 1 else ''} ohne Platz auf diesem Blatt", 7.5, MUTED)
                    break
                self.text(QRectF(lx, ly, side, 11), f"{z.name}, {sheet.floor_name(r.floor)}" if floor is None and z.also else z.name, 8.2, weight=QFont.Weight.DemiBold)
                used = self.text(QRectF(lx, ly + 10, side, 60), zone_text(self.doc, z, r, sheet), 7.4, MUTED if r.ok else QColor("#B3261E"))
                ly += 14 + used


    def key_map(self, field: QRectF, sheet, k: float, name: str):
        """Übersicht aller Teile oben rechts und Schnittmarken in der Mitte der Überlappung."""
        p, (rw, rh) = self.p, room(self.W, self.H)
        full_w, full_h = sheet.width * k, sheet.height * k
        parts = _parts(sheet, k, self.W, self.H)
        _, tx, ty = next(t for t in parts if t[0] == name)
        p.setPen(QPen(INK, 0.9, Qt.PenStyle.DashLine))
        half, tick = OVERLAP / 2, 14
        for cut in ([half] if tx else []) + ([rw - half] if tx + rw < full_w - 0.5 else []):
            for a, b in ((field.top(), field.top() + tick), (field.bottom() - tick, field.bottom())):
                p.drawLine(QPointF(field.x() + cut, a), QPointF(field.x() + cut, b))
        for cut in ([half] if ty else []) + ([rh - half] if ty + rh < full_h - 0.5 else []):
            for a, b in ((field.left(), field.left() + tick), (field.right() - tick, field.right())):
                p.drawLine(QPointF(a, field.y() + cut), QPointF(b, field.y() + cut))
        m = min(90 / full_w, 70 / full_h)
        box = QRectF(field.right() - full_w * m - 22, field.y() + 18, full_w * m, full_h * m)
        if field.width() < box.width() + 44 or field.height() < box.height() + 60:  # schmaler Rest, die Übersicht steht auf den anderen Teilen
            return
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(255, 255, 255, 235))
        p.drawRect(box.adjusted(-4, -4, 4, 4))
        for n, a, b in parts:
            r = QRectF(box.x() + a * m, box.y() + b * m, min(rw, full_w - a) * m, min(rh, full_h - b) * m)
            p.setPen(QPen(INK, 0.5))
            p.setBrush(QColor("#BCD3EA") if n == name else Qt.BrushStyle.NoBrush)
            p.drawRect(r)
            if n == name or len(parts) <= 9:
                self.text(QRectF(r.x(), r.center().y() - 4, r.width(), 9), n, 6.5, flags=Qt.AlignmentFlag.AlignHCenter)
        p.setBrush(Qt.BrushStyle.NoBrush)

    def shot(self, shot: Shot, opt, pr: PrintSet, how: str | None = None):
        leaf = shot.leaf
        self.plan(leaf.sheet, replace(opt, hidden=not pr.hidden, symbol=plansets.SYMBOLS[pr.symbols][1]), leaf.floor, how=how, kind=leaf.kind, ghost=pr.ghost, ratio=pr.ratio, tile=shot.tile)


class _Pdf(Page):
    """PDF-Datei mit Plankopf."""

    def __init__(self, doc: Doc, path, paper: str, wide: bool, total: int = 0):
        self.paper = paper
        self.w = QPdfWriter(path)
        self.w.setResolution(300)
        self.layout(wide)
        self.w.setTitle(doc.project.name)
        self.w.setCreator(f"{APP_NAME} {__version__}")
        p = QPainter()
        if not p.begin(self.w):
            raise OSError("Die PDF lässt sich an dieser Stelle nicht speichern.")
        self.k = 300 / 72
        p.scale(self.k, self.k)
        super().__init__(doc, p, self.w.width() / self.k, self.w.height() / self.k, 1, total)

    def layout(self, wide: bool):
        turn = QPageLayout.Orientation.Landscape if wide else QPageLayout.Orientation.Portrait
        self.w.setPageLayout(QPageLayout(QPageSize(QPageSize.PageSizeId[self.paper]), turn, QMarginsF(0, 0, 0, 0)))

    def new_page(self, wide: bool = True):
        self.layout(wide)
        if not self.w.newPage():
            raise OSError("Die PDF lässt sich nicht vollständig schreiben.")
        self.W, self.H = self.w.width() / self.k, self.w.height() / self.k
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


def _directory(pdf: _Pdf, sheets: list[Shot], pr: PrintSet, first: int):
    """Blattverzeichnis. Ein zerteilter Plan steht einmal darin, mit allen seinen Blättern."""
    rows, at = [], first
    for leaf in plansets.leaves(pdf.doc.project, pr):
        own = [s for s in sheets if (s.leaf.sheet is leaf.sheet, s.leaf.floor, s.leaf.kind) == (True, leaf.floor, leaf.kind)]
        s, _, k = leaf.sheet, *fit(leaf.sheet, pr.paper, pr.orient, pr.ratio)
        rows.append([f"{at} bis {at + len(own) - 1}" if len(own) > 1 else str(at), s.name,
                     "" if not s.floors else "alle Geschosse" if leaf.floor is None else s.floor_name(leaf.floor),
                     plansets.KINDS[leaf.kind], f"1:{s.m_per_px / k / PT:.0f}" if s.m_per_px else "ohne Maßstab"])
        at += len(own)
    y = pdf.table("Blattverzeichnis", ["Blatt", "Plan", "Geschoss", "Planart", "Maßstab"], rows, [7, 24, 20, 18, 9], EDGE)
    project = pdf.doc.project
    index = f"{project.revisions[-1].index}, " if project.revisions else ""
    facts = [["Projekt", project.name], ["Kunde", project.customer], ["Adresse", project.address], ["Bearbeitet von", project.author],
             ["Stand", index + date.today().strftime("%d.%m.%Y")]]
    facts = [f for f in facts if f[1]]
    if y > pdf.H - 60 - 15 * len(facts):
        pdf.new_page()
        y = EDGE
    pdf.table("Projekt", ["Angabe", "Wert"], facts, [14, 64], y)


def _listed(doc: Doc, opt, pr: PrintSet) -> list:
    """Notizen, deren Nummer auf einem der gewählten Blätter steht."""
    if "notes" not in pr.lists or notes.mode(doc.project) != notes.LISTE:
        return []
    found = {x.id: x for leaf in plansets.leaves(doc.project, pr) for x in shown_notes(doc, options(leaf, opt, pr), leaf.sheet)}
    return sorted(found.values(), key=lambda x: x.nr)


def _lists(pdf: _Pdf, listed: list, pr: PrintSet):
    """Listen hinter den Plänen, jede nur, wenn sie gewählt ist."""
    doc = pdf.doc
    if listed:
        pdf.new_page()
        pdf.table("Notizen zum Plan", *note_rows(listed), [5, 16, 22, 80], EDGE)
    y = None
    head, rows = device_rows(doc)
    ch, cr = cable_rows(doc)
    if not rows and not cr:
        return

    def start(need):
        nonlocal y
        if y is None or y > pdf.H - need:
            pdf.new_page()
            y = EDGE
    if rows and "devices" in pr.lists:  # Notizen stehen schon im Plan oder in der Notizliste
        start(0)
        y = pdf.table("Geräteliste", head[:-1], [r[:-1] for r in rows], [9, 16, 18, 14, 10, 9, 9, 7, 9, 11, 6, 7], y)
    if cr and "cables" in pr.lists:
        start(110)
        y = pdf.table("Kabelliste", ch, cr, [10, 14, 10, 10, 12, 10], y)
    if "tech" in pr.lists:
        facts = summary_rows(doc)
        start(60 + 15 * len(facts))
        pdf.table("Technik", ["Kennzahl", "Wert"], facts, [14, 32], y)


def _count(doc: Doc, pr: PrintSet, draw) -> int:
    """Seiten, die `draw` hinter einer ersten Seite anlegt."""
    buf = QBuffer()
    buf.open(QIODevice.OpenModeFlag.WriteOnly)
    pdf = _Pdf(doc, buf, pr.paper, True)
    try:
        draw(pdf)
        return pdf.page - 1
    finally:
        pdf.p.end()


def shot_image(doc: Doc, shot: Shot, opt, pr: PrintSet, k: float, page: int, total: int, how: str | None = None) -> QImage:
    """Ein Planblatt als Bild mit `k` Bildpunkten je Punkt."""
    w, h = paper_size(pr.paper, shot.wide)
    img = QImage(max(round(w * k), 1), max(round(h * k), 1), QImage.Format.Format_RGB32)
    if img.isNull():
        raise OSError("Das Blatt ist als Bild zu groß.")
    img.fill(0xFFFFFFFF)
    p = QPainter(img)
    try:
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.scale(k, k)
        Page(doc, p, w, h, page, total).shot(shot, opt, pr, how)
    finally:
        p.end()
    return img


def write_pdf(doc: Doc, path: str, opt, prints: PrintSet | None = None) -> None:
    """Alle gewählten Pläne und Listen in eine Datei. Ohne `prints` gilt die Auswahl im Projekt."""
    pr = prints or doc.project.prints
    sheets = shots(doc.project, pr)
    if not sheets:
        raise OSError("Es ist kein Blatt gewählt.")
    toc = pr.toc and len(plansets.leaves(doc.project, pr)) > 1
    listed = _listed(doc, opt, pr)
    front = 1 + _count(doc, pr, lambda pdf: _directory(pdf, sheets, pr, 1)) if toc else 0
    total = front + len(sheets) + _count(doc, pr, lambda pdf: _lists(pdf, listed, pr))
    pdf = _Pdf(doc, path, pr.paper, toc or sheets[0].wide, total)
    pdf.annex = bool(listed)
    try:
        if toc:
            _directory(pdf, sheets, pr, front + 1)
        for i, s in enumerate(sheets):
            if toc or i:
                pdf.new_page(s.wide)
            pdf.shot(s, opt, pr)
        _lists(pdf, listed, pr)
    finally:
        pdf.p.end()


def names(project, ext: str) -> list[str]:
    """Dateinamen für die Ausgabe je Blatt, in jedem Dateisystem gültig. Die Nummer hält sie eindeutig."""
    out = []
    for i, s in enumerate(shots(project), 1):
        title = s.title.removesuffix(f", {plansets.KINDS['all']}")
        project_name = (project.name or APP_NAME)[:max(119 - len(title) - 3, 40)].strip()  # die Nummer muss stehen bleiben
        name = re.sub(r'[/\\:*?"<>|\x00-\x1f]', "-", f"{project_name} {i:02} {title}")
        out.append(name[:120].strip(" .") + ext)
    return out


def image_mode(project, chosen: str | None = None) -> str:
    """Art der Notizen auf einzelnen Bildern: Ohne Anhang steht der Text im Plan."""
    how = chosen or notes.mode(project)
    return notes.PLAN if how == notes.LISTE else how


def write_each(doc: Doc, folder: str, opt) -> list[Path]:
    """Jedes Planblatt als eigene PDF oder als Bild mit 200 dpi. Notizen hängen als Liste an der PDF, im Bild steht ihr Text im Plan.

    Fertige Dateien bleiben, wenn ein späteres Blatt scheitert.
    """
    pr = doc.project.prints
    sheets = shots(doc.project, pr)
    if not sheets:
        raise OSError("Es ist kein Blatt gewählt.")
    done = []
    for i, (s, name) in enumerate(zip(sheets, names(doc.project, ".png" if pr.out == "pngs" else ".pdf")), 1):
        path = Path(folder) / name
        try:
            if pr.out == "pngs":
                if not shot_image(doc, s, opt, pr, 200 / 72, i, len(sheets), image_mode(doc.project)).save(str(path)):
                    raise OSError("Datei nicht schreibbar")
            else:
                pdf = _Pdf(doc, str(path), pr.paper, s.wide, len(sheets))
                try:
                    pdf.page = i
                    pdf.shot(s, opt, pr)
                    if notes.mode(doc.project) == notes.LISTE and (own := shown_notes(doc, options(s.leaf, opt, pr), s.leaf.sheet)):
                        pdf.new_page()
                        pdf.table("Notizen zum Plan", *note_rows(own), [5, 16, 22, 80], EDGE)
                finally:
                    pdf.p.end()
        except OSError as e:
            raise OSError(f"„{name}“: {e.strerror or e} Fertig sind {len(done)} von {len(sheets)} Blättern.") from e
        done.append(path)
    return done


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
