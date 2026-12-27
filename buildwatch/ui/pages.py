"""Setzt Dokumente auf Seiten. Dieselben Seiten dienen der Vorschau, der PDF-Datei und als Grundlage der ODT-Datei."""
from __future__ import annotations

import base64
from dataclasses import dataclass, field, replace
from datetime import date
from functools import lru_cache
from html import escape

from PySide6.QtCore import QByteArray, QMarginsF, QPointF, QRectF, QSizeF, Qt
from PySide6.QtGui import (QColor, QFont, QFontMetricsF, QImage, QPageLayout, QPageSize, QPainter, QPainterPath, QPdfWriter, QPen, QTextDocument,
                           QTextDocumentWriter, QTextLayout, QTextOption)

from .. import APP_NAME, __version__, notes, plansets
from ..docs import engine
from ..docs.engine import Book, Card, Context, Heading, Images, Pairs, Plan, Sign, Table, Text, Title
from ..docs.forms import BY_KEY, Document
from . import render, report
from .doc import Doc
from .theme import font

A4 = (595.0, 842.0)
A3_WIDE = (1191.0, 842.0)
LEFT, RIGHT, TOP, BOTTOM = 62.0, 48.0, 56.0, 54.0  # links Platz zum Lochen
INK, MUTED, LINE, SOFT, BRAND = QColor("#1A2A37"), QColor("#566874"), QColor("#C4D0D7"), QColor("#EEF2F4"), QColor("#1D4F91")
W = QFont.Weight
K = 10  # Schrift wird zehnfach gesetzt, damit auch halbe Punktgrößen stimmen


@lru_cache(maxsize=20000)
def wrap(text: str, px: float, width: float, weight=W.Medium) -> tuple[str, ...]:
    """Zeilen, die in `width` passen. Überlange Wörter werden getrennt."""
    out = []
    f = font(px * K, weight)
    opt = QTextOption()
    opt.setWrapMode(QTextOption.WrapMode.WrapAtWordBoundaryOrAnywhere)
    for para in text.split("\n"):
        if not para.strip():
            out.append("")
            continue
        lay = QTextLayout(para, f)
        lay.setTextOption(opt)
        lay.beginLayout()
        while (line := lay.createLine()).isValid():
            line.setLineWidth(max(width, 8) * K)
            out.append(para[line.textStart():line.textStart() + line.textLength()].rstrip())
        lay.endLayout()
    return tuple(out)


def advance(text: str, px: float, weight=W.Medium) -> float:
    return QFontMetricsF(font(px * K, weight)).horizontalAdvance(text) / K


@dataclass
class Sheet:
    size: tuple[float, float]
    ops: list = field(default_factory=list)  # Funktionen (Painter, Seitentext)
    title: str = ""
    plain: bool = False  # ohne Kopf und Fuß


class Layout:
    """Sammelt Seiten. Gezeichnet wird erst, wenn die Seitenzahl feststeht."""

    def __init__(self, doc: Doc, book: Book, profile: dict | None = None):
        self.doc, self.book, self.profile = doc, book, profile or {}
        self.pages: list[Sheet] = []
        self.toc: list[tuple[int, str, int]] = []  # Ebene, Text, Seitennummer ab 0
        self.y = 0.0
        self.heading = ""
        self.images: dict[int, QImage] = {}

    # --- Grundlagen ---
    @property
    def width(self):
        return A4[0] - LEFT - RIGHT

    @property
    def room(self):
        return A4[1] - BOTTOM - self.y

    def page(self, title: str, size=A4, plain=False):
        self.pages.append(Sheet(size, title=title, plain=plain))
        self.heading = title
        self.y = TOP + 8

    def need(self, h: float):
        if h > self.room and self.y > TOP + 10:
            self.page(self.heading)

    def op(self, fn):
        self.pages[-1].ops.append(fn)

    def lines(self, rows, x, y, px, color=INK, weight=W.Medium, lead=1.32, right: float | None = None, center: float | None = None):
        """`right`: rechtsbündig an dieser Breite."""
        def draw(p, _):
            p.save()
            p.scale(1 / K, 1 / K)
            p.setFont(font(px * K, weight))
            p.setPen(color)
            for i, t in enumerate(rows):
                dx = right - advance(t, px, weight) if right is not None else (center - advance(t, px, weight)) / 2 if center is not None else 0
                p.drawText(QPointF((x + dx) * K, (y + px + i * px * lead) * K), t)
            p.restore()
        self.op(draw)

    def rule(self, x0, y0, x1, y1, color=LINE, w=0.6):
        self.op(lambda p, _: (p.setPen(QPen(color, w)), p.drawLine(QPointF(x0, y0), QPointF(x1, y1))))

    def fill(self, x, y, w, h, color=SOFT):
        self.op(lambda p, _: p.fillRect(QRectF(x, y, w, h), color))

    def paragraph(self, text, px=9.5, color=INK, weight=W.Medium, x=LEFT, width=None, after=6.0):
        lead = px * 1.36
        for t in wrap(text, px, width or self.width, weight):
            self.need(lead)
            self.lines([t], x, self.y, px, color, weight)
            self.y += lead
        self.y += after

    # --- Bausteine ---
    def add(self, blocks: list, title: str, level: int = 0):
        plans = []
        for i, b in enumerate(blocks):
            nxt = blocks[i + 1] if i + 1 < len(blocks) else None
            if isinstance(b, Title):
                self.title(b, title)
                self.toc.append((level, title, len(self.pages) - 1))
            elif isinstance(b, Heading):
                last = blocks[i + 2] if i + 2 < len(blocks) else None
                self.head(b, nxt, self.pairs_height(nxt) + 78 if isinstance(nxt, Pairs) and isinstance(last, Sign) else 0)
                if b.level == 2:
                    self.toc.append((level + 1, b.text, len(self.pages) - 1))
            elif isinstance(b, Text):
                self.paragraph(b.text, color=MUTED if b.muted else INK, px=8.5 if b.muted else 9.5)
            elif isinstance(b, Pairs):
                if isinstance(nxt, Sign):  # Unterschriften nicht allein auf eine Seite setzen
                    self.need(self.pairs_height(b) + 78)
                self.pairs(b)
            elif isinstance(b, Table):
                self.table(b)
            elif isinstance(b, Images):
                self.photos(b.items)
            elif isinstance(b, Card):
                self.card(b)
            elif isinstance(b, Plan):
                plans.append(b)  # Pläne kommen als eigene Blätter ans Ende des Dokuments
            elif isinstance(b, Sign):
                self.sign(b)
        for b in plans:
            self.plan(b)
            self.toc.append((level + 1, f"Plan: {b.sheet.title(b.floor)}", len(self.pages) - 1))

    def title(self, b: Title, text: str):
        self.page(text)
        px = 21
        for t in wrap(text, px, self.width - 120, W.DemiBold):
            self.lines([t], LEFT, self.y, px, weight=W.DemiBold)
            self.y += px * 1.18
        self.y += 2
        p = self.book.p
        sub = [p.name] + ([f"Nr. {p.number}"] if p.number else []) + ([b.sub] if b.sub else [])
        self.paragraph(", ".join(sub), 9.5, MUTED, after=8)
        self.rule(LEFT, self.y, LEFT + self.width, self.y, BRAND, 1.6)
        self.y += 10

    def pairs_height(self, b: Pairs) -> float:
        return min(sum(max(len(wrap(v, 9.5, self.width - 150)), 1) * 13 + 9 for _, v in b.rows), 300)

    def head(self, b: Heading, nxt, keep: float = 0):
        px = {2: 13, 3: 10.5}.get(b.level, 13)
        follow = 0 if nxt is None else 60 if isinstance(nxt, (Table, Card)) else 30
        if isinstance(nxt, Images):
            follow = 190
        if isinstance(nxt, Pairs) and nxt.rows:  # so viel braucht die erste Zeile, sonst bliebe die Überschrift allein
            follow = max(follow, 13 * min(max(len(wrap(nxt.rows[0][1], 9.5, self.width - 150)), 1), 3) + 18)
        follow = max(follow, keep)
        first = self.y < TOP + 90
        self.y += 0 if first and b.level == 2 else 10 if b.level == 2 else 5
        self.need(px * 1.4 + follow)
        self.lines(wrap(b.text, px, self.width, W.DemiBold), LEFT, self.y, px, BRAND if b.level == 2 else INK, W.DemiBold)
        self.y += px * 1.32 * len(wrap(b.text, px, self.width, W.DemiBold)) + (5 if b.level == 2 else 3)

    def pairs(self, b: Pairs, x=LEFT, width=None, px=9.5, label_w=150.0):
        width = width or self.width
        lead = px * 1.36
        for k, v in b.rows:
            kl = wrap(k, px - 0.8, label_w - 10)
            vl = wrap(v, px, width - label_w) if v else ()
            self.need(max(len(kl), min(len(vl), 3), 1) * lead + 5)
            top = self.y
            self.lines(kl, x, top + 0.6, px - 0.8, MUTED)
            if not v:  # Schreiblinie für fehlende Pflichtangaben
                self.rule(x + label_w, top + lead + 3, x + width, top + lead + 3, INK, 0.5)
                self.y = top + max(lead + 9, len(kl) * lead + 4)
                continue
            page = len(self.pages)
            for t in vl:
                self.need(lead)
                self.lines([t], x + label_w, self.y, px)
                self.y += lead
            if len(self.pages) == page:
                self.y = max(self.y, top + len(kl) * lead)
            self.y += 4
        self.y += 4

    def table(self, b: Table, px=8.4, x=LEFT, width=None):
        width = width or self.width
        total = sum(b.widths)
        cols = [w / total * width for w in b.widths]
        lead, pad = px * 1.3, 5.0

        def header():
            rows = [wrap(t, px - 0.6, w - 8, W.DemiBold) for t, w in zip(b.head, cols)]
            h = max(len(r) for r in rows) * lead + 7
            self.fill(x, self.y, width, h)
            cx = x
            for i, (r, w) in enumerate(zip(rows, cols)):
                self.lines(r, cx + 4, self.y + 3, px - 0.6, MUTED, W.DemiBold, 1.3, right=w - 8 if i in b.right else None)
                cx += w
            self.y += h
        first = [wrap(t, px, w - 8) for t, w in zip(b.rows[0], cols)] if b.rows else []
        self.need(24 + (16 if 0 in b.groups else 0) + min(max((len(c) for c in first), default=1), 8) * lead + pad)
        header()
        for i, r in enumerate(b.rows):
            weight = W.DemiBold if b.total and i == len(b.rows) - 1 else W.Medium
            cells = [wrap(str(t), px, w - 8, weight) for t, w in zip(r, cols)]
            n = max(len(c) for c in cells)
            h = max(n * lead + pad, 19 if not any(r) or not all(r) else 0)
            group = b.groups.get(i)
            full = A4[1] - BOTTOM - TOP - 50
            if h + (18 if group else 0) > self.room and h < full:
                self.page(self.heading)
                header()
            if group:
                self.y += 3
                self.lines([group], x + 4, self.y + 2, px + 0.6, BRAND, W.DemiBold)
                self.y += 16
            at = 0
            while True:  # sehr hohe Zeilen laufen über mehrere Seiten
                fit = max(int((self.room - pad) / lead), 1) if h >= full else n
                part = [c[at:at + fit] for c in cells]
                ph = h if fit >= n else max(len(c) for c in part) * lead + pad
                cx = x
                for j, (c, w) in enumerate(zip(part, cols)):
                    if c:
                        self.lines(c, cx + 4, self.y + 2, px, weight=weight, lead=1.3, right=w - 8 if j in b.right else None)
                    cx += w
                self.y += ph
                at += fit
                if at >= n:
                    break
                self.page(self.heading)
                header()
            self.rule(x, self.y, x + width, self.y)
        self.y += 10

    def image(self, data: bytes) -> QImage:
        k = id(data)
        if k not in self.images:
            img = QImage.fromData(data)
            if max(img.width(), img.height()) > 2000:
                img = img.scaled(2000, 2000, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation)
            self.images[k] = img
        return self.images[k]

    def picture(self, img: QImage, x, y, w, h):
        if img.isNull():
            return
        s = QSizeF(img.size()).scaled(QSizeF(w, h), Qt.AspectRatioMode.KeepAspectRatio)
        self.op(lambda p, _: p.drawImage(QRectF(x, y, s.width(), s.height()), img))
        return s

    def photos(self, items, x=LEFT, width=None, h=160.0):
        width = width or self.width
        w = (width - 12) / 2
        for i in range(0, len(items), 2):
            self.need(h + 24)
            for j, (data, caption) in enumerate(items[i:i + 2]):
                px = x + j * (w + 12)
                s = self.picture(self.image(data), px, self.y, w, h)
                self.lines(wrap(caption, 8, w)[:2], px, self.y + (s.height() if s else 0) + 3, 8, MUTED)
            self.y += h + 26

    def card(self, b: Card):
        """Zweispaltige Angaben, darunter Referenzbilder."""
        px, lead, label = 8.6, 8.6 * 1.32, 74.0
        w = (self.width - 16) / 2
        half = (len(b.rows) + 1) // 2
        cols = [b.rows[:half], b.rows[half:]]

        def height(rows):
            return sum(max(len(wrap(v, px, w - label)), len(wrap(k, px - 0.6, label - 6))) * lead + 3 for k, v in rows)
        h = 24 + max(height(c) for c in cols)
        self.need(h + (186 * ((len(b.images) + 1) // 2)) + 8 if b.images else h + 8)
        self.fill(LEFT, self.y, self.width, 18)
        self.lines([b.title], LEFT + 6, self.y + 3.4, 10, BRAND, W.DemiBold)
        self.lines([b.sub], LEFT + 14 + advance(b.title, 10, W.DemiBold), self.y + 3.4, 10)
        y0 = self.y + 24
        for i, rows in enumerate(cols):
            y, x = y0, LEFT + i * (w + 16)
            for k, v in rows:
                kl, vl = wrap(k, px - 0.6, label - 6), wrap(v, px, w - label)
                self.lines(kl, x, y + 0.5, px - 0.6, MUTED)
                self.lines(vl, x + label, y, px)
                y += max(len(kl), len(vl)) * lead + 3
        self.y += h + 4
        if b.images:
            self.photos(b.images)
        self.y += 4

    def plan(self, b: Plan):
        self.page(self.heading, A3_WIDE, plain=True)
        opt = plan_options(self.doc)
        doc = self.doc

        def draw(p, no):
            report.Page(doc, p, *A3_WIDE, no).plan(b.sheet, opt, b.floor, notes.doc_mode(doc.project))
        self.op(draw)
        self.y = A4[1]  # der nächste Baustein beginnt auf einer neuen Seite

    def sign(self, b: Sign):
        n = len(b.roles)
        w = (self.width - 18 * (n - 1)) / n
        self.need(74)
        y = self.y + 44
        for i, r in enumerate(b.roles):
            x = LEFT + i * (w + 18)
            self.rule(x, y, x + w, y, INK, 0.7)
            self.lines([r], x, y + 4, 9, weight=W.DemiBold)
            self.lines(["Ort, Datum, Name, Unterschrift"], x, y + 16, 7.5, MUTED)
        self.y += 78

    # --- Hinweisschild ---
    def warning_sign(self, d: Document):
        b, v = self.book, self.book.flat()
        self.page(d.title, plain=True)
        x, w = 48.0, A4[0] - 96
        self.op(lambda p, _: _camera_mark(p, x, 48, 132))
        head = "Achtung\nVideoüberwachung"
        self.lines(head.split("\n"), x + 156, 62, 33, weight=W.DemiBold, lead=1.15)
        self.rule(x, 200, x + w, 200, BRAND, 3)
        self.y = 216
        get = lambda doc, key: next(b._shown(f, "") for s in BY_KEY[doc].sections for f in s.fields if f.key == key)
        contact = [t for t in (str(v.get("betreiber.telefon") or ""), str(v.get("betreiber.mail") or "")) if t]
        rep = str(v.get("betreiber.vertreter") or "")
        rows = [("Verantwortlich", "\n".join(t for t in (b.p.customer, get("schild", "betreiber.anschrift"), f"Vertreten durch {rep}" if rep else "", ", ".join(contact)) if t.strip()) if b.p.customer.strip() else "")]
        if v.get("dsb.status") == "Benannt":
            rows.append(("Datenschutzbeauftragter", get("schild", "dsb.kontakt")))
        for title, key in (("Zwecke", "auto.zwecke"), ("Speicherdauer", "auto.dauer")):
            got = engine_auto(b, key, d)
            rows.append((title, "; ".join(got[0].rows[0][1].split("\n")) if got else ""))
        rows.insert(-1, ("Rechtsgrundlage", get("schild", "ds.rechtsgrundlage")))
        if str(v.get("ds.rechtsgrundlage")).startswith("Art. 6 Abs. 1 Buchst. f"):
            rows.insert(-1, ("Berechtigte Interessen", get("schild", "ds.interesse_kurz")))
        rows.append(("Ihre Rechte", "Auskunft, Berichtigung, Löschung, Einschränkung, Widerspruch und Beschwerde bei der Aufsichtsbehörde"
                     if "Buchst. a" not in str(v.get("ds.rechtsgrundlage")) else "Auskunft, Berichtigung, Löschung, Einschränkung, Widerruf und Beschwerde bei der Aufsichtsbehörde"))
        rows.append(("Vollständige Informationen", get("schild", "ds.info_ort")))
        hidden = b.layout(d.key)
        for s in hidden["felder"].values():
            for f in s:
                t = str(b.values.get(f["key"], "") or "")
                if t.strip() or f.get("must"):
                    rows.append((f["label"], t))
        px = 13.0
        while px > 8 and sum(max(len(wrap(t, px, w - 150)), 1) * px * 1.36 + 13 for _, t in rows) > A4[1] - 216 - 46:
            px -= 0.5
        for k, t in rows:
            top = self.y
            self.lines(wrap(k, px - 2.5, 140, W.DemiBold), x, top + 1.6, px - 2.5, MUTED, W.DemiBold)
            vl = wrap(t, px, w - 150)
            if t:
                self.lines(vl, x + 150, top, px, lead=1.36)
            else:
                self.rule(x + 150, top + px * 1.4, x + w, top + px * 1.4, INK, 0.7)
            self.y += max(len(vl), 1) * px * 1.36 + 6
            self.rule(x, self.y, x + w, self.y)
            self.y += 7

    # --- Gesamtdokumentation ---
    def cover(self):
        b, p = self.book, self.book.p
        self.page("Deckblatt", plain=True)
        logo = self.logo()
        if logo and not logo.isNull():
            s = QSizeF(logo.size()).scaled(QSizeF(190, 80), Qt.AspectRatioMode.KeepAspectRatio)
            self.op(lambda q, _: q.drawImage(QRectF(LEFT, 60, s.width(), s.height()), logo))
        y = 250.0
        self.lines(["Dokumentation der Videoanlage"], LEFT, y, 13, BRAND, W.DemiBold)
        y += 26
        for t in wrap(p.name, 34, self.width, W.DemiBold)[:4]:
            self.lines([t], LEFT, y, 34, weight=W.DemiBold)
            y += 40
        y += 6
        for t in (p.address, p.customer):
            for u in wrap(t, 14, self.width) if t.strip() else ():
                self.lines([u], LEFT, y, 14, MUTED)
                y += 20
        self.rule(LEFT, y + 14, LEFT + self.width, y + 14, BRAND, 2)
        firm = str(b.values.get("errichter.firma") or "")
        rev = f"Stand {p.revisions[-1].index}, " if p.revisions else ""
        self.lines([t for t in (firm, rev + date.today().strftime("%d.%m.%Y"), f"Projekt {p.number}" if p.number else "") if t], LEFT, y + 28, 10.5, lead=1.5)

    def logo(self) -> QImage | None:
        data = self.profile.get("logo")
        try:
            return QImage.fromData(base64.b64decode(data)) if data else None
        except (ValueError, TypeError):
            return None

    def insert_toc(self):
        """Inhaltsverzeichnis nach dem Deckblatt. Die Seitenzahlen verschieben sich um seine eigenen Seiten."""
        entries, body, px = self.toc, self.pages, 9.5
        heights = [17 if lvl else 24 for lvl, _, _ in entries]
        per, n = A4[1] - BOTTOM - TOP - 60, 1
        used = 0.0
        for h in heights:
            if used + h > per:
                n, used = n + 1, 0.0
            used += h
        self.pages, self.toc = [], []
        self.title(Title("Inhalt"), "Inhalt")
        for (lvl, t, page), h in zip(entries, heights):
            if self.y + h > A4[1] - BOTTOM:
                self.page("Inhalt")
            weight = W.Medium if lvl else W.DemiBold
            x = LEFT + 14 * lvl
            y = self.y + (0 if lvl else 6)
            no = str(page + 1 + n)
            self.lines([t], x, y, px, INK if not lvl else MUTED, weight)
            self.lines([no], LEFT, y, px, INK if not lvl else MUTED, weight, right=self.width)
            a, z = x + advance(t, px, weight) + 6, LEFT + self.width - advance(no, px, weight) - 6
            if z > a:
                self.op(lambda p, _, a=a, z=z, y=y: (p.setPen(QPen(LINE, 0.8, Qt.PenStyle.DotLine)), p.drawLine(QPointF(a, y + px), QPointF(z, y + px))))
            self.y += h
        front = self.pages
        while len(front) < n:
            front.append(Sheet(A4, title="Inhalt"))
        self.pages = body[:1] + front + body[1:]
        self.toc = [(lvl, t, page + n) for lvl, t, page in entries]

    # --- Zeichnen ---
    def paint(self, p: QPainter, i: int):
        s, n = self.pages[i], len(self.pages)
        no = f"{i + 1} von {n}" if n > 1 else "1"
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        if not s.plain:
            self._frame(p, s, no)
        for op in s.ops:
            p.save()
            op(p, no)
            p.restore()

    def _frame(self, p, s, no):
        pr = self.book.p
        small = Layout(self.doc, self.book)
        small.pages = [Sheet(A4)]
        firm = str(self.book.values.get("errichter.firma") or "")
        small.lines([firm], LEFT, 26, 8, MUTED)
        logo = self.logo()
        if logo and not logo.isNull():
            q = QSizeF(logo.size()).scaled(QSizeF(110, 30), Qt.AspectRatioMode.KeepAspectRatio)
            small.op(lambda q_, _: q_.drawImage(QRectF(A4[0] - RIGHT - q.width(), 16, q.width(), q.height()), logo))
        y = A4[1] - 36
        small.rule(LEFT, y, A4[0] - RIGHT, y)
        rev = f", Stand {pr.revisions[-1].index}" if pr.revisions else ""
        left = wrap(f"{pr.name}{rev}, {s.title}", 8, self.width - 130)[:1]
        small.lines(left, LEFT, y + 6, 8, MUTED)
        small.lines([f"{date.today():%d.%m.%Y}, Seite {no}"], LEFT, y + 6, 8, MUTED, right=self.width)
        for op in small.pages[0].ops:
            p.save()
            op(p, no)
            p.restore()

    def image_of(self, i: int, width: int) -> QImage:
        w, h = self.pages[i].size
        img = QImage(width, max(round(width * h / w), 1), QImage.Format.Format_RGB32)
        img.fill(0xFFFFFFFF)
        p = QPainter(img)
        p.scale(width / w, width / w)
        self.paint(p, i)
        p.end()
        return img

    def write_pdf(self, path: str, title: str):
        w = QPdfWriter(path)
        w.setResolution(300)
        w.setTitle(title)
        w.setCreator(f"{APP_NAME} {__version__}")
        w.setPageMargins(QMarginsF(0, 0, 0, 0))

        def form(s):
            wide = s.size == A3_WIDE
            w.setPageLayout(QPageLayout(QPageSize(QPageSize.PageSizeId.A3 if wide else QPageSize.PageSizeId.A4),
                                        QPageLayout.Orientation.Landscape if wide else QPageLayout.Orientation.Portrait, QMarginsF(0, 0, 0, 0)))
        form(self.pages[0])
        p = QPainter()
        if not p.begin(w):
            raise OSError("Die PDF lässt sich an dieser Stelle nicht speichern.")
        try:
            for i, s in enumerate(self.pages):
                if i:
                    form(s)
                    w.newPage()
                p.save()
                p.scale(300 / 72, 300 / 72)
                self.paint(p, i)
                p.restore()
        finally:
            p.end()


def plan_options(doc) -> render.Options:
    """Pläne in Dokumenten sind vollständig, auch wenn im Plan etwas ausgeblendet ist. Symbole so groß wie in der PDF-Ausgabe."""
    return render.Options(hidden=False, symbol=plansets.SYMBOLS[doc.project.prints.symbols][1])


def engine_auto(book: Book, key: str, d: Document):
    from ..docs import auto
    ctx = Context()
    ctx.doc = d
    return auto.blocks(book, key, ctx)


def _camera_mark(p: QPainter, x: float, y: float, size: float):
    """Bildzeichen einer Kamera auf blauem Grund."""
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(BRAND)
    p.drawRoundedRect(QRectF(x, y, size, size), size * 0.08, size * 0.08)
    p.translate(x, y)
    p.scale(size / 100, size / 100)
    p.setBrush(QColor("white"))
    p.save()
    p.translate(47, 42)
    p.rotate(16)
    p.drawRoundedRect(QRectF(-27, -11, 46, 22), 4, 4)
    lens = QPainterPath()
    lens.moveTo(19, -7)
    lens.lineTo(30, -11)
    lens.lineTo(30, 11)
    lens.lineTo(19, 7)
    lens.closeSubpath()
    p.drawPath(lens)
    p.restore()
    p.setPen(QPen(QColor("white"), 6, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))
    p.drawPolyline([QPointF(40, 54), QPointF(33, 72), QPointF(17, 72)])
    p.drawLine(QPointF(17, 62), QPointF(17, 82))


# --- Zusammenstellung ---
def run_title(book: Book, d: Document, run: str) -> str:
    if not run:
        return d.title
    f = next(f for s in d.sections for f in s.fields if f.key == "w.datum")
    when = book._shown(f, run)
    return f"{d.title} {when}" if when else f"{d.title} Nr. {book.runs(d).index(run) + 1}"


def single(doc: Doc, book: Book, d: Document, run: str = "", empty: bool = False, profile: dict | None = None) -> Layout:
    lay = Layout(doc, book, profile)
    if d.key == "schild":
        lay.warning_sign(d)
    else:
        lay.add(book.blocks(d, Context(run=run, empty=empty)), run_title(book, d, run))
    return lay


def whole(doc: Doc, book: Book, members=None, empty: bool = False, profile: dict | None = None) -> Layout:
    lay = Layout(doc, book, profile)
    lay.cover()
    for d, run, blocks in engine.bundle(book, members, empty):
        lay.add(blocks, run_title(book, d, run))
    lay.insert_toc()
    return lay


# --- ODT ---
def to_html(doc: Doc, parts: list[tuple[str, list]]) -> tuple[str, dict[str, QImage]]:
    images: dict[str, QImage] = {}
    out = []

    def img(q: QImage, width: int) -> str:
        if q.isNull():
            return ""
        name = f"bild{len(images)}.png"
        images[name] = q.scaledToWidth(1600, Qt.TransformationMode.SmoothTransformation) if q.width() > 1600 else q
        return f"<img src='{name}' width='{width}'>"
    e = lambda t: escape(str(t)).replace("\n", "<br>")

    def pairs(rows):
        return "<table width='100%' cellpadding='3'>" + "".join(
            f"<tr><td width='32%' style='color:#566874'>{e(k)}</td><td>{e(v) if v else '_' * 40}</td></tr>" for k, v in rows) + "</table><p></p>"
    for title, blocks in parts:
        for b in blocks:
            if isinstance(b, Title):
                brk = " style='page-break-before:always'" if out else ""
                out.append(f"<h1{brk}>{e(title)}</h1>")
            elif isinstance(b, Heading):
                out.append(f"<h{b.level}>{e(b.text)}</h{b.level}>")
            elif isinstance(b, Text):
                out.append(f"<p>{e(b.text)}</p>")
            elif isinstance(b, Pairs):
                out.append(pairs(b.rows))
            elif isinstance(b, Table):
                total = sum(b.widths)
                h = "".join(f"<th align='left' bgcolor='#EEF2F4' width='{w / total * 100:.0f}%'>{e(t)}</th>" for t, w in zip(b.head, b.widths))
                rows = []
                for i, r in enumerate(b.rows):
                    if i in b.groups:
                        rows.append(f"<tr><td colspan='{len(b.head)}'><b>{e(b.groups[i])}</b></td></tr>")
                    rows.append("<tr>" + "".join(f"<td{' align=right' if j in b.right else ''}>{e(t) or '&nbsp;'}</td>" for j, t in enumerate(r)) + "</tr>")
                out.append(f"<table width='100%' border='1' cellspacing='0' cellpadding='3'><thead><tr>{h}</tr></thead>{''.join(rows)}</table><p></p>")
            elif isinstance(b, Card):
                out.append(f"<h3>{e(b.title)}, {e(b.sub)}</h3>" + pairs(b.rows)
                           + "".join(f"<p>{img(QImage.fromData(d), 300)}<br>{e(c)}</p>" for d, c in b.images))
            elif isinstance(b, Images):
                out += [f"<p>{img(QImage.fromData(d), 400)}<br>{e(c)}</p>" for d, c in b.items]
            elif isinstance(b, Plan):
                out.append(f"<p>{img(report.sheet_image(doc, b.sheet, replace(plan_options(doc), floor=b.floor, others=b.floor is None), 1600, notes.doc_mode(doc.project)), 600)}<br>{e(b.sheet.title(b.floor))}</p>")
            elif isinstance(b, Sign):
                out.append("<p></p><p></p>" + "".join(f"<p>{'_' * 45}<br>{e(r)}: Ort, Datum, Name, Unterschrift</p>" for r in b.roles))
    return "<html><body style='font-family:sans-serif;font-size:10pt'>" + "".join(out) + "</body></html>", images


def write_odt(doc: Doc, path: str, parts: list[tuple[str, list]]) -> None:
    html, images = to_html(doc, parts)
    t = QTextDocument()
    for name, q in images.items():
        t.addResource(QTextDocument.ResourceType.ImageResource, name, q)
    t.setHtml(html)
    w = QTextDocumentWriter(path, QByteArray(b"odf"))
    if not w.write(t):
        raise OSError("Die Datei lässt sich an dieser Stelle nicht speichern.")
