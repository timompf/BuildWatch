"""Axis-Katalog: Filter, Sortierung und Trefferliste, in der linken Leiste und beim Modellwechsel."""
from __future__ import annotations

import json

from PySide6.QtCore import QMimeData, QPoint, QRect, QSettings, QSize, Qt, Signal
from PySide6.QtGui import QDrag, QFont, QIcon, QPalette
from PySide6.QtWidgets import (QAbstractItemView, QCheckBox, QFrame, QGridLayout, QHBoxLayout, QListWidget, QListWidgetItem, QMenu, QPushButton, QScrollArea, QStackedLayout,
                               QStyle, QStyledItemDelegate, QStyleOptionViewItem, QToolButton, QVBoxLayout, QWidget)

from .. import catalog, products
from . import datasheet, icons, theme
from .render import num
from .widgets import Combo, FieldReset, Option, OptionalSpin, Raster, Slot, Tabs, Trimmed, button, fixed_scroll, keep_space, label
from .zonehelp import ZoneHelp, swatch

CLEAR_TIP = "Leert alle Filter und das Suchfeld. Die Sortierung bleibt."
MIME = "application/x-buildwatch-device"
ROLE = Qt.ItemDataRole.UserRole
# Beschriftung, Suchwort, Erklärung
PLACE = [("Außen", "außen", "Für den Außenbereich"), ("Innen", "innen", "Nur für innen")]
IMAGE = [("4K", "4k", "3840 × 2160"), ("Weitwinkel", "weitwinkel", "Ab 100° waagerecht"), ("Tele", "tele", "Bis 35° oder enger")]
EQUIP = [
    ("Nacht und Erkennung", [("IR-Licht", "ir", "Eingebaute Infrarot-Beleuchtung"),
                             ("Weißlicht", "weisslicht", "Eingebautes weißes Licht für Farbe bei Nacht"),
                             ("Kennzeichen", "kennzeichen", "Für AXIS License Plate Verifier oder Kennzeichenerfassung geeignet"),
                             ("Radar", "radar", "Kamera und Radar in einem Gerät"),
                             ("KI im Gerät", "ki", "Recheneinheit für lernende Verfahren (DLPU)")]),
    ("Ausrichten", [("PTRZ", "ptrz", "Bildausschnitt bei der Montage aus der Ferne einstellen: schwenken, neigen, drehen, meist auch zoomen"),
                    ("Motorzoom", "motorzoom", "Brennweite aus der Ferne verstellbar"),
                    ("Bildstabilisierung", "bildstabilisierung", "Gegen Schwingungen, etwa am Mast")]),
    ("Ton", [("Mikrofon", "mikrofon", "Eingebaut oder als Variante lieferbar"),
             ("Ohne Mikrofon", "ohnemikrofon", "Kein eingebautes Mikrofon und kein Akustiksensor, mindestens in einer Variante")]),
    ("Gehäuse", [("Schlagfest IK10", "ik10", "Gehäuse IK10 oder besser"), ("Frost bis −40 °C", "frost", "Betrieb bis mindestens −40 °C"),
                 ("Edelstahl", "edelstahl", "Für Küste, Lebensmittel und Industrie"),
                 ("Fahrzeug", "fahrzeug", "Für Busse und Bahnen")]),
]
LIMITS = {"min_mp": ("Auflösung", [("beliebig", 0), ("ab 4 MP", 4), ("ab 5 MP", 5), ("ab 8 MP", 8), ("ab 12 MP", 12)]),
          "min_ir": ("IR-Reichweite", [("beliebig", 0), ("ab 20 m", 20), ("ab 30 m", 30), ("ab 40 m", 40), ("ab 50 m", 50), ("ab 100 m", 100)]),
          "max_poe": ("PoE", [("beliebig", 0), ("bis Klasse 3 (12,95 W)", 3), ("bis Klasse 4 (25,5 W)", 4)])}
EITHER = [{"außen", "innen"}, {"mikrofon", "ohnemikrofon"}]  # schließen einander aus
WORDS = {w: name for name, w, _ in [*PLACE, *IMAGE, *(c for _, chips in EQUIP for c in chips)]}


def _tele_reach(p: products.Product) -> float:
    return products.reach(p, 125.0)


# Schlüssel, Beschriftung, Wert (None = keine Angabe, steht immer am Ende), zuerst der größte, Text in der Zeile
SORTS = [
    ("", "Axis-Reihenfolge", None, False, None),
    ("name", "Modellname", lambda p: (p.model, p.variant), False, None),
    ("linie", "Produktlinie", lambda p: (list(products.LINES).index(p.line), p.model), False, lambda p: f"{p.line}-Linie"),
    ("mp", "Auflösung", lambda p: p.res[0] * p.res[1] * p.heads, True, None),
    ("weit", "Weitester Winkel", lambda p: p.hfov[0], True, None),
    ("eng", "Engster Winkel", lambda p: p.hfov[1], False, None),
    ("weite", "Reichweite", _tele_reach, True, lambda p: f"Wahrnehmen bis {num(_tele_reach(p), 0)} m"),
    ("ir", "IR-Reichweite", lambda p: p.ir, True, None),
    ("ik", "Schlagfestigkeit", lambda p: p.traits.ik or None, True, lambda p: f"IK{p.traits.ik:02d}" if p.traits.ik else "ohne IK-Angabe"),
    ("frost", "Kältefestigkeit", lambda p: p.traits.temp[0] if p.traits.temp else None, False,
     lambda p: f"ab {p.traits.temp[0]} °C".replace("-", "−") if p.traits.temp else "ohne Temperatur"),
    ("poe", "PoE-Bedarf", lambda p: p.poe_class, False, lambda p: f"PoE {p.poe_class}"),
]


def ordered(items: list, key: str, flip: bool = False) -> list:
    """Nach einem Merkmal sortiert. Gleiche Werte bleiben in der Reihenfolge des Katalogs."""
    _, _, value, down, _ = next((s for s in SORTS if s[0] == key), SORTS[0])
    if not value:
        return items[::-1] if flip else items
    known = [p for p in items if value(p) is not None]
    return sorted(known, key=value, reverse=down != flip) + [p for p in items if value(p) is None]


def start_drag(source: QWidget, key: str, template: dict, icon) -> None:
    m = QMimeData()
    m.setData(MIME, json.dumps({"type": key, "template": template}).encode())
    d = QDrag(source)
    d.setMimeData(m)
    d.setPixmap(icon.pixmap(32, 32))
    d.setHotSpot(d.pixmap().rect().center())
    d.exec(Qt.DropAction.CopyAction)


def facts(p: products.Product, long: bool = False, lead: str = "") -> str:
    """Eckdaten in einer Zeile. Vorn steht immer die Bauform, danach `lead`, etwa der Wert, nach dem sortiert ist."""
    w, h = p.res
    a, b = p.hfov
    out = [products.FORMS[p.form].split(" ")[-1], "4K" if p.res == (3840, 2160) else f"{round(w * h / 1e6)} MP",
           f"{a:.0f}°" if a == b else f"{a:.0f}–{b:.0f}°"]
    if p.ir != 0:
        out.append(f"IR {p.ir:g} m" if p.ir else "IR")
    if p.traits.remote in ("ptrz", "ptr"):
        out.append("PTRZ")
    if p.heads > 1:
        out[1] = f"{p.heads} × {out[1]}"
    if long:
        out[0] = products.FORMS[p.form]
        out[1] = f"{f'{p.heads} × ' if p.heads > 1 else ''}{w} × {h}"
        out += ["außen" if p.outdoor else "innen", f"PoE-Klasse {p.poe_class}"]
    if lead:
        out.insert(1, lead)
    return ", ".join(out)


def zone_reach(p: products.Product, norm: str) -> str:
    """Reichweite je Zone, bei Zoomobjektiven von weit bis eng."""
    rows = []
    for v in reversed(catalog.levels(norm)):
        a, b = (products.reach(p, v.px_m, w) for w in p.hfov)
        rows.append(f"{v.name}: bis {num(a)} m" if p.hfov[0] == p.hfov[1] else f"{v.name}: bis {num(a)} m weit, {num(b)} m eng")
    return "\n".join(rows)


def details(p: products.Product) -> str:
    """Merkmale für den Hinweis: Montage, Gehäuse, Ton, Erkennung."""
    t = p.traits
    out = [{"ptrz": "PTRZ: Ausrichten und Zoom aus der Ferne", "ptr": "PTRZ ohne Zoom: Ausrichten aus der Ferne",
            "pt": "Schwenken und Neigen aus der Ferne"}.get(t.remote), "Motorzoom" if t.motor_zoom else None,
           ", ".join([*t.ip, *([f"IK{t.ik:02d}"] if t.ik else [])]) or None,
           f"{t.temp[0]} bis {t.temp[1]} °C".replace("-", "−") if t.temp else None,
           {"ja": "Mikrofon eingebaut", "optional": "Mikrofon als Variante", "akustik": "Akustiksensor"}.get(t.mic)]
    names = {"kennzeichen": "Kennzeichen", "radar": "Radar", "weisslicht": "Weißlicht", "edelstahl": "Edelstahl",
             "fahrzeug": "für Fahrzeuge", "eis": "Bildstabilisierung", "ki": "KI im Gerät"}
    return "\n".join([f"Produktlinie {p.line}: {products.LINES[p.line][0]}"] + [v for v in out if v] + ([", ".join(names[f] for f in names if f in t.flags)] if t.flags else []))


class _Row(QStyledItemDelegate):
    """Zwei Zeilen: Modell, darunter die Eckdaten."""

    def sizeHint(self, o, i):
        return QSize(120, 46)

    def paint(self, p, o, i):
        o = QStyleOptionViewItem(o)
        self.initStyleOption(o, i)
        prod, icon = i.data(ROLE), i.data(Qt.ItemDataRole.DecorationRole)
        o.text, o.icon = "", QIcon()
        o.widget.style().drawControl(QStyle.ControlElement.CE_ItemViewItem, o, p, o.widget)
        r = o.rect.adjusted(10, 4, -8, -4)
        icon.paint(p, QRect(r.left(), r.center().y() - 12, 24, 24))
        r.setLeft(r.left() + 34)
        f = QFont(o.font)
        f.setWeight(QFont.Weight.DemiBold)
        half = r.height() // 2
        for text, font, role, top in ((prod.name.removeprefix("Axis "), f, QPalette.ColorRole.Text, 0),
                                      (facts(prod, r.width() > 380, i.data(ROLE + 1) or ""), o.font, QPalette.ColorRole.PlaceholderText, half)):
            p.setFont(font)
            p.setPen(o.palette.color(role))
            line = QRect(r.left(), r.top() + top, r.width(), half)
            p.drawText(line, Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft,
                       p.fontMetrics().elidedText(text, Qt.TextElideMode.ElideRight, line.width()))


class _List(QListWidget):
    template = None  # liefert die Vorlage zu einem Modell

    def startDrag(self, _):
        if it := self.currentItem():
            p = it.data(ROLE)
            start_drag(self, p.type_key, self.template(p), it.icon())


class CatalogView(QWidget):
    """Filter, Sortierung und Trefferliste."""
    picked = Signal(object)
    reset = Signal()
    filled = Signal()
    TAGS = 6  # Zellen für gesetzte Filter über der Liste. Sind es mehr, nennt die letzte den Rest

    def __init__(self, key: str = "liste", norm: str = "iec", beside: bool = False):
        """`key`: Unter diesem Namen bleiben Filter und Sortierung auch nach dem Beenden gespeichert.

        `beside`: Filter fest neben der Liste statt zum Aufklappen.
        """
        super().__init__()
        self.text = ""
        self.beside = beside
        self.key, self.norm = f"katalog/{key}", norm
        self.suggested: dict | None = None  # Vorschlag zur geplanten Art, solange er gilt, wird nichts gespeichert
        self.reach: dict[float, float] = {}  # px/m: Mindestentfernung in m, auch für Zonen der anderen Norm
        self.lines: dict[str, Option] = {}
        self.forms: dict[str, Option] = {}
        self.chips: dict[str, Option] = {}
        self.limits: dict[str, Combo] = {}
        self.more = self._panel(beside)
        self.more_btn = QPushButton("Filter")
        self.more_btn.setAutoDefault(False)
        self.more_btn.setProperty("filter", True)
        self.more_btn.setFixedWidth(84)
        self.more_btn.clicked.connect(self._show_more)
        self.sort = Combo()
        self.sort.setAccessibleName("Sortieren nach")
        self.sort.setToolTip("Sortieren nach")
        for k, name, *_ in SORTS:
            self.sort.addItem(name, k)
        self.sort.currentIndexChanged.connect(lambda _: self._sorted(False))
        self.flip = QToolButton()
        self.flip.setCheckable(True)
        self.flip.setProperty("flip", True)
        self.flip.setFixedSize(32, 32)
        self.flip.toggled.connect(lambda _: self._sorted())
        self.count = label("", "muted")
        self.clear_btn = button("Alle zurücksetzen", self.clear)
        self.clear_btn.setToolTip(CLEAR_TIP)
        self.clear_btn.setProperty("link", True)
        self.clear_btn.setAutoDefault(False)
        if not beside:
            keep_space(self.clear_btn)
        columns = 3 if beside else 2
        self.tags = Raster(columns, self.TAGS // columns, 24, "Kein Filter gesetzt")
        head = QHBoxLayout()
        head.addWidget(self.count, 1)
        head.addWidget(self.clear_btn)
        self.none = label("Kein Modell passt. Einen Filter entfernen oder alle zurücksetzen. Suchen lassen sich Modell, Bauform und "
                          "Schlagwörter wie „4K“, „außen“, „IR“, „8 MP“, „P-Serie“ oder „Vandalismus“.", "muted", True)
        self.none.setAlignment(Qt.AlignmentFlag.AlignTop)
        self.list = _List()
        fixed_scroll(self.list)
        self.list.template = self.template
        self.list.setItemDelegate(_Row(self.list))
        self.list.setUniformItemSizes(True)
        self.list.setDragEnabled(True)
        self.list.setVerticalScrollMode(QAbstractItemView.ScrollMode.ScrollPerPixel)
        self.list.setAccessibleName("Axis-Modelle")
        self.list.itemClicked.connect(lambda i: self.picked.emit(i.data(ROLE)))
        self.list.itemActivated.connect(lambda i: self.picked.emit(i.data(ROLE)))
        outer = QHBoxLayout(self)
        outer.setContentsMargins(0, 8, 0, 0)
        outer.setSpacing(16)
        box = QVBoxLayout()
        box.setSpacing(8)
        tools = QHBoxLayout()
        tools.setSpacing(4)
        if beside:
            self.more_btn.hide()
            self.more_count.hide()
            tools.addWidget(label("Sortieren nach", "muted"))
            tools.addSpacing(4)
        else:
            tools.addWidget(self.more_btn)
            tools.addSpacing(4)
        outer.addLayout(box, 1)
        if beside:
            outer.addWidget(self.more)
        tools.addWidget(self.sort, 1)
        tools.addWidget(self.flip)
        box.addLayout(tools)
        box.addWidget(self.tags)
        box.addLayout(head)
        self.hits = QStackedLayout()  # Liste und Hinweis auf derselben Fläche
        self.hits.addWidget(self.list)
        self.hits.addWidget(self.none)
        box.addLayout(self.hits, 1)
        self.sheet_btn = button("Datenblatt", self.show_sheet)
        self.sheet_btn.setAutoDefault(False)
        self.sheet_btn.setEnabled(False)
        self.sheet_btn.setToolTip("Was das gewählte Modell kann. Geht auch mit der rechten Maustaste")
        self.list.currentItemChanged.connect(lambda i, _: self.sheet_btn.setEnabled(i is not None))
        self.list.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.list.customContextMenuRequested.connect(self._row_menu)
        box.addWidget(self.sheet_btn)
        self.apply_state(self._saved())

    # --- Aufbau der Filter ---
    def _chip(self, name: str, word: str, tip: str) -> Option:
        b = Option(name)
        b.setToolTip(f"{tip}\n{Option.HOW}")
        b.toggled.connect(lambda on: self._toggled(word, on))
        self.chips[word] = b
        return b

    def _limit(self, key: str) -> Combo:
        title, options = LIMITS[key]
        c = Combo()
        c.setAccessibleName(title)
        for name, value in options:
            c.addItem(name, value)
        c.currentIndexChanged.connect(lambda _: self._edited())
        FieldReset(c, title)
        self.limits[key] = c
        return c

    def _panel(self, beside: bool) -> QFrame:
        """Filter auf drei Seiten. Zum Aufklappen bleibt die Fläche offen, während die Treffer mitlaufen."""
        w = QFrame(self) if beside else QFrame(self, Qt.WindowType.Popup)
        w.setObjectName("popup")
        w.setFixedWidth(400)
        self.pages = QStackedLayout(w)
        page = QWidget()
        box = QVBoxLayout(page)
        box.setContentsMargins(16, 6, 16, 8)
        box.setSpacing(0)
        self.pages.addWidget(page)
        self.tabs = Tabs(" (0)")
        self.tabs.setExpanding(True)
        self.sheets = QStackedLayout()
        for name, build in (("Modell", self._model_page), ("Bild, Reichweite", self._image_page), ("Ausstattung", self._equip_page)):
            self.tabs.addTab(name)
            sheet = QWidget(page)  # ohne Elternteil blitzt die Seite beim Aufbau als eigenes Fenster auf
            col = QVBoxLayout(sheet)
            col.setContentsMargins(0, 12, 0, 8)
            col.setSpacing(8)
            build(col)
            col.addStretch(1)
            self.sheets.addWidget(sheet)
        self.tabs.currentChanged.connect(self.sheets.setCurrentIndex)
        box.addWidget(self.tabs)
        box.addLayout(self.sheets, 1)
        self.more_count = label("", "muted")
        self.clear_all = button("Alle zurücksetzen", self.clear)
        self.clear_all.setToolTip(CLEAR_TIP)
        self.clear_all.setAutoDefault(False)
        self.clear_all.setProperty("small", True)
        foot = QHBoxLayout()
        foot.addWidget(self.more_count, 1)
        foot.addWidget(self.clear_all)
        box.addLayout(foot)
        return w

    @staticmethod
    def _title(box, text: str, first: bool = False):
        w = label(text, "section")
        if first:
            w.setStyleSheet("padding-top: 0")
        box.addWidget(w)

    @staticmethod
    def _name(text: str):
        w = label(text)
        w.setFixedWidth(theme.LABEL_W)  # Felder aller Seiten an einer Kante
        return w

    def _model_page(self, box):
        self._title(box, "Produktlinie", True)
        col = QVBoxLayout()
        col.setSpacing(4)
        for k, (text, original) in products.LINES.items():
            b = Option(f"{k}", text)
            b.setToolTip(f"Axis: „{original}“\n{Option.HOW}")
            b.toggled.connect(lambda _: self._line_changed())
            self.lines[k] = b
            col.addWidget(b)
        box.addLayout(col)
        row = QHBoxLayout()
        row.addWidget(self._name("Serie"))
        self.series = Combo()
        self.series.setAccessibleName("Serie")
        FieldReset(self.series, "Serie")
        self.series.currentIndexChanged.connect(lambda _: self._edited())
        row.addWidget(self.series, 1)
        self.series_out = QCheckBox("ausschließen")
        self.series_out.setToolTip("Alle Modelle außer dieser Serie zeigen")
        self.series_out.toggled.connect(lambda _: self._edited())
        row.addWidget(self.series_out)
        box.addSpacing(4)
        box.addLayout(row)
        self._title(box, "Bauform")
        flow = Raster(2)
        for k, v in products.FORMS.items():
            self.forms[k] = b = Option(v)
            b.setToolTip(Option.HOW)
            b.toggled.connect(lambda _: self._edited())
            flow.add(b)
        box.addWidget(flow)
        self._title(box, "Einsatzort")
        flow = Raster(2)
        for c in PLACE:
            flow.add(self._chip(*c))
        box.addWidget(flow)
        box.addSpacing(4)
        box.addWidget(label(Option.HOW, "muted", True))

    def _image_page(self, box):
        row = QHBoxLayout()
        row.addWidget(self._name("Auflösung"))
        row.addWidget(self._limit("min_mp"), 1)
        box.addLayout(row)
        row = QHBoxLayout()
        row.addWidget(label("Öffnungswinkel"), 1)
        self.angle = []
        for name in ("von", "bis"):
            s = OptionalSpin(360, "°")
            s.setAccessibleName(f"Öffnungswinkel {name}")
            FieldReset(s, f"Öffnungswinkel {name}")
            s.setToolTip("Waagerechter Bildwinkel. Es passen Modelle, die sich auf einen Winkel in diesem Bereich einstellen lassen.")
            s.valueChanged.connect(lambda _: self._edited())
            s.setFixedWidth(98)
            self.angle.append(s)
            row.addWidget(label(name, "muted"))
            row.addWidget(s)
        box.addLayout(row)
        flow = Raster(3)
        for c in IMAGE:
            flow.add(self._chip(*c))
        box.addWidget(flow)
        head = QHBoxLayout()
        self._title(head, "Reichweite je Zone, mindestens")
        head.addStretch(1)
        b = button("Hilfe", lambda: self._page(1))
        b.setProperty("link", True)
        b.setAutoDefault(False)
        b.setToolTip("Was bedeuten die Zonen?")
        head.addWidget(b, 0, Qt.AlignmentFlag.AlignBottom)
        box.addLayout(head)
        self.zone_grid = QGridLayout()
        self.zone_grid.setHorizontalSpacing(8)
        self.zone_grid.setVerticalSpacing(4)
        self.zone_grid.setColumnStretch(0, 1)
        box.addLayout(self.zone_grid)
        box.addWidget(label("Alle Angaben gelten zusammen, bei einer Einstellung des Objektivs, Tageslicht und üblicher Montagehöhe. "
                            "Beim Einsetzen stellt BuildWatch den passenden Winkel ein.", "muted", True))
        self.zones: dict[float, OptionalSpin] = {}

    def _equip_page(self, box):
        for i, (title, chips) in enumerate(EQUIP):
            self._title(box, title, not i)
            flow = Raster(2, cell=26)
            for c in chips:
                flow.add(self._chip(*c))
            box.addWidget(flow)
            if not i:
                row = QHBoxLayout()
                row.addWidget(self._name(LIMITS["min_ir"][0]))
                row.addWidget(self._limit("min_ir"), 1)
                box.addLayout(row)
        self._title(box, "Stromversorgung")
        row = QHBoxLayout()
        row.addWidget(self._name(LIMITS["max_poe"][0]))
        row.addWidget(self._limit("max_poe"), 1)
        box.addLayout(row)

    def _fill_zones(self):
        """Zonen der Norm des Projekts mit Eingabefeld, dazu die Hilfeseite."""
        while self.zone_grid.count():
            self.zone_grid.takeAt(0).widget().deleteLater()
        self.zones = {}
        for r, v in enumerate(reversed(catalog.levels(self.norm))):
            s = OptionalSpin(9999, " m")
            s.setAccessibleName(f"Reichweite {v.name}")
            FieldReset(s, f"Reichweite {v.name}")
            s.setFixedWidth(128)
            s.setValue(int(self.reach.get(v.px_m, 0)))
            s.valueChanged.connect(lambda m, px=v.px_m: self._zone(px, m))
            name = label(f"{swatch(v.color)} {v.name}")
            for w in (name, s):
                w.setToolTip(f"{num(v.px_m, 0 if v.px_m % 1 == 0 else 1)} Pixel je Meter. {v.more}")
            self.zone_grid.addWidget(name, r, 0)
            self.zone_grid.addWidget(s, r, 1)
            self.zones[v.px_m] = s
        if self.pages.count() > 1:
            self.pages.removeWidget(old := self.pages.widget(1))
            old.deleteLater()
        page = QWidget()
        box = QVBoxLayout(page)
        box.setContentsMargins(16, 12, 16, 16)
        back = button("Zurück zu den Filtern", lambda: self._page(0))
        back.setAutoDefault(False)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        fixed_scroll(scroll)
        scroll.setWidget(ZoneHelp(self.norm))
        box.addWidget(scroll, 1)
        box.addWidget(back, 0, Qt.AlignmentFlag.AlignLeft)
        self.pages.addWidget(page)

    def _fill_series(self, keep: str | None = None):
        """Serien der gewählten Linien."""
        keep = self.series.currentData() if keep is None else keep
        lines = [k for k, b in self.lines.items() if b.isChecked()]
        seen: dict[str, int] = {}
        for p in products.all_products():
            if (not lines or p.line in lines) and not self.lines[p.line].banned:
                seen[p.series] = seen.get(p.series, 0) + 1
        self.series.blockSignals(True)
        self.series.clear()
        self.series.addItem("Alle Serien", "")
        for k in sorted(seen):
            self.series.addItem(f"{k} ({seen[k]})", k)
        self.series.setCurrentIndex(max(self.series.findData(keep or ""), 0))
        self.series.blockSignals(False)

    # --- Bedienung ---
    def set_norm(self, norm: str):
        if norm != self.norm:
            self.norm = norm
            self._fill_zones()
            self.fill()

    def _zone(self, px: float, m: int):
        self.reach[px] = m
        self._edited()

    def _page(self, i: int):
        self.pages.setCurrentIndex(i)

    def _line_changed(self):
        self._fill_series()
        self._edited()

    def _toggled(self, word: str, on: bool):
        for pair in EITHER:
            if on and word in pair:
                self._quiet(self.chips[next(iter(pair - {word}))], False)
        self._edited()

    def _sorted(self, keep_flip: bool = True):
        if not keep_flip:  # jedes Merkmal beginnt mit seiner üblichen Richtung
            self._quiet(self.flip, False)
        self._edited()
        self.list.scrollToTop()

    @staticmethod
    def _quiet(w, value):
        """Wert setzen, ohne neu zu suchen."""
        w.blockSignals(True)
        if isinstance(w, Option):
            w.banned = False
            w.update()
        w.setChecked(value) if hasattr(w, "setChecked") else w.setCurrentIndex(value) if isinstance(w, Combo) else w.setValue(value)
        w.blockSignals(False)

    def _show_more(self):
        self._page(0)
        for w in (self.more, *self.more.findChildren(QWidget)):
            w.ensurePolished()  # erst mit der Gestaltung stimmt die Höhe
        self.more.resize(self.more.width(), max(self.pages.widget(0).heightForWidth(self.more.width()), self.more.minimumSizeHint().height()))
        at = self.more_btn.mapToGlobal(self.more_btn.rect().topLeft())
        # Am Fenster ausrichten: Wayland verrät nicht, wo es auf dem Bildschirm liegt
        area = QRect(self.window().mapToGlobal(QPoint(0, 0)), self.window().size())
        x = min(self.mapToGlobal(self.rect().topRight()).x() + 12, area.right() - self.more.width())
        y = max(min(at.y() - 40, area.bottom() - self.more.height()), area.top())
        self.more.move(x, y)
        self.more.show()

    def clear(self):
        for w in (*self.lines.values(), *self.forms.values(), *self.chips.values()):
            self._quiet(w, False)
        for w in self.limits.values():
            self._quiet(w, 0)
        for s in (*self.angle, *self.zones.values()):
            self._quiet(s, 0)
        self._fill_series("")
        self._quiet(self.series_out, False)
        self.reach.clear()
        self.text = ""
        self._edited()
        self.reset.emit()

    # --- Merken ---
    def _state(self) -> dict:
        """Gerade gesetzte Filter und Sortierung, im Format von `apply_state`."""
        on = lambda group: [k for k, b in group.items() if b.isChecked()]
        return {"lines": on(self.lines), "series": self.series.currentData(), "forms": on(self.forms), "chips": on(self.chips),
                "limits": {k: c.currentData() for k, c in self.limits.items() if c.currentIndex() > 0},
                "angle": [s.value() for s in self.angle], "reach": {px: m for px, m in self.reach.items() if m},
                "sort": self.sort.currentData(), "flip": self.flip.isChecked(), "out": self._out()}

    def _edited(self):
        if self.suggested is None:
            QSettings().setValue(self.key, json.dumps(self._state()))
        self.fill()

    def _out(self) -> dict:
        """Ausgeschlossene Kriterien."""
        no = lambda group: [k for k, b in group.items() if b.banned]
        return {"lines": no(self.lines), "forms": no(self.forms), "chips": no(self.chips), "series": self.series_out.isChecked()}

    def _saved(self) -> dict:
        """Zuletzt gespeicherter Stand, leer bei unlesbaren Angaben."""
        try:
            v = json.loads(QSettings().value(self.key, "") or "{}")
            out = {"lines": list(v.get("lines", [])), "series": str(v.get("series") or ""), "forms": list(v.get("forms", [])),
                   "chips": list(v.get("chips", [])), "limits": dict(v.get("limits", {})), "angle": [int(a) for a in v.get("angle", [])],
                   "reach": {float(px): int(m) for px, m in dict(v.get("reach", {})).items()},
                   "sort": str(v.get("sort") or ""), "flip": bool(v.get("flip"))}
            no = dict(v.get("out", {}))
            out["out"] = {**{k: list(no.get(k, [])) for k in ("lines", "forms", "chips")}, "series": bool(no.get("series"))}
            if v.get("form"):  # bis 0.6.0 gab es genau eine Bauform
                out["forms"].append(v["form"])
            elif "ptz" in out["chips"]:
                out["forms"].append("ptz")
            return out
        except (ValueError, TypeError, AttributeError):
            return {}

    def apply_state(self, v: dict):
        """Filter und Sortierung setzen, ohne sie zu speichern. Was fehlt, wird geleert, Unbekanntes bleibt weg."""
        chips, limits = v.get("chips", []), v.get("limits", {})
        self.reach = dict(v.get("reach", {}))
        for k, c in self.limits.items():
            self._quiet(c, max(c.findData(limits.get(k, 0)), 0))
        for k, b in self.lines.items():
            self._quiet(b, k in v.get("lines", []))
        for k, b in self.forms.items():
            self._quiet(b, k in v.get("forms", []))
        for word, b in self.chips.items():
            self._quiet(b, word in chips and not any(word in e and next(iter(e - {word})) in chips for e in EITHER))
        for s, a in zip(self.angle, [*v.get("angle", []), 0, 0]):
            self._quiet(s, a)
        self._quiet(self.sort, max(self.sort.findData(v.get("sort", "")), 0))
        self._quiet(self.flip, v.get("flip", False))
        no = v.get("out", {})
        for key, group in (("lines", self.lines), ("forms", self.forms), ("chips", self.chips)):
            for k, b in group.items():
                b.banned = k in no.get(key, []) and not b.isChecked()
        self._quiet(self.series_out, bool(no.get("series")))
        self._fill_series(v.get("series", ""))
        self._fill_zones()
        self.fill()

    # --- Vorschlag zur geplanten Art ---
    def has_saved(self) -> bool:
        """Gibt es gespeicherte Filter, die hier etwas ändern? Nicht dazu zählen Sortierung und Bauformen, wenn der Vorschlag eine vorgibt."""
        v = self._saved()
        if not v:
            return False
        no, free = v["out"], not (self.suggested or {}).get("forms")
        return bool(v["lines"] or v["series"] or v["chips"] or no["lines"] or no["chips"] or free and (v["forms"] or no["forms"])
                    or any(v["limits"].values()) or any(v["angle"]) or any(v["reach"].values()))

    def suggest(self, type_key: str) -> bool:
        """Nur Modelle der geplanten Art zeigen, ohne die gespeicherten Filter und ohne sie zu ändern."""
        state = products.SUGGEST.get(type_key)
        if not state:
            return False
        self.suggested, v = state, self._saved()
        self.apply_state({**state, "sort": v.get("sort", ""), "flip": v.get("flip", False)})
        return True

    def add_saved(self):
        """Gespeicherte Filter dazunehmen. Bei Widerspruch gewinnt, was gerade gesetzt ist, dann die geplante Art."""
        v, now, plan = self._saved(), self._state(), self.suggested or {}
        if not v:
            return
        no, old = now["out"], v["out"]
        allowed = lambda key, words: [w for w in words if w not in no[key]]
        forms = now["forms"] or allowed("forms", plan.get("forms", []))
        chips = list(dict.fromkeys([*now["chips"], *allowed("chips", plan.get("chips", []))]))
        pairs = lambda words: set().union(*(e for e in EITHER if e & set(words)))  # außen/innen und mit/ohne Mikrofon
        picked = bool(now["series"]) and not no["series"]  # eine gewählte Serie verträgt keine andere Linie
        self.apply_state({
            **now, "chips": chips + [w for w in allowed("chips", v["chips"]) if w not in pairs(chips)],
            "forms": forms or allowed("forms", v["forms"]),
            "lines": now["lines"] or ([] if picked else allowed("lines", v["lines"])),
            "series": now["series"] or v["series"],
            "limits": {**v["limits"], **now["limits"]}, "reach": {**v["reach"], **now["reach"]},
            "angle": now["angle"] if any(now["angle"]) else v["angle"],
            # Was gesetzt ist, gilt in apply_state vor einem Ausschluss
            "out": {"forms": no["forms"] + ([] if forms else old["forms"]), "lines": no["lines"] + ([] if picked else old["lines"]),
                    "chips": no["chips"] + [w for w in old["chips"] if w not in pairs(no["chips"])],
                    "series": no["series"] if now["series"] else old["series"]}})

    # --- Treffer ---
    def _limits_set(self) -> dict:
        """Filter auf Winkel und Zonen, nur die der gewählten Norm."""
        return {"angle": tuple(s.value() for s in self.angle), "zones": {px: s.value() for px, s in self.zones.items() if s.value()}}

    def aim(self, p: products.Product) -> float | None:
        """Einzustellender Winkel, wenn nach Winkel oder Reichweite gefiltert ist."""
        f = self._limits_set()
        return products.aim(p, **f) if any(f["angle"]) or f["zones"] else None

    def template(self, p: products.Product) -> dict:
        a = self.aim(p)
        return {"katalog": p.name, **({"winkel": a} if a else {})}

    def _tests(self) -> dict:
        """Gesetzte Filter je Gruppe. Innerhalb von Linie und Bauform genügt ein Treffer, sonst müssen alle passen."""
        out = {}
        if lines := {k for k, b in self.lines.items() if b.isChecked()}:
            out["linie"] = lambda p: p.line in lines
        if forms := {k for k, b in self.forms.items() if b.isChecked()}:
            out["form"] = lambda p: p.form in forms
        if series := self.series.currentData():
            out["serie"] = lambda p, no=self.series_out.isChecked(): (p.series == series) != no
        for w, b in self.chips.items():
            if b.isChecked():
                out[w] = lambda p, w=w: products.fits(p, w)
        for g, group, has in self._groups():  # Ausschlüsse gelten einzeln, jeder zählt
            for k, b in group.items():
                if b.banned:
                    out[("ohne", g, k)] = lambda p, k=k, has=has: not has(p, k)
        return out

    def _groups(self):
        return (("linie", self.lines, lambda p, k: p.line == k), ("form", self.forms, lambda p, k: p.form == k),
                ("wort", self.chips, products.fits))

    def _count(self, base: list, tests: dict):
        """Schreibt an jede Auswahl, wie viele Modelle sie ergibt. Ohne Treffer ist sie gesperrt."""
        fails = [(p, {g for g, t in tests.items() if not t(p)}) for p in base]

        def show(b, n):
            b.set_count(n)
            b.setEnabled(b.isChecked() or b.banned or n > 0)

        swap = {"linie"} if self.series_out.isChecked() else {"linie", "serie"}
        for k, b in self.lines.items():  # ein Klick auf eine andere Linie hebt eine unpassende Serie auf
            show(b, sum(p.line == k and f <= swap for p, f in fails))
        for k, b in self.forms.items():
            show(b, sum(p.form == k and f <= {"form"} for p, f in fails))
        for w, b in self.chips.items():
            free = {w}.union(*(e for e in EITHER if w in e))
            show(b, sum(f <= free and products.fits(p, w) for p, f in fails))
        for g, group, _ in self._groups():
            for k, b in group.items():
                if b.banned:  # so viele Modelle fehlen nur wegen dieses Ausschlusses
                    show(b, sum(f == {("ohne", g, k)} for _, f in fails))

    def _active(self) -> list[tuple[int, str, object]]:
        """Gesetzte Filter: Seite, Beschriftung und wie man sie wieder löst."""
        off = lambda b: lambda: b.setChecked(False)
        free = lambda b: b.nextCheckState  # von „ausgeschlossen“ geht es zu „frei“
        first = lambda c: lambda: c.setCurrentIndex(0)
        out = [(0, f"{k}-Linie", off(b)) for k, b in self.lines.items() if b.isChecked()]
        if self.series.currentData():
            out.append((0, f"{'ohne ' if self.series_out.isChecked() else ''}Serie {self.series.currentData()}", first(self.series)))
        out += [(0, products.FORMS[k], off(b)) for k, b in self.forms.items() if b.isChecked()]
        page = {**{w: 0 for _, w, _ in PLACE}, **{w: 1 for _, w, _ in IMAGE}}
        out += [(page.get(w, 2), WORDS[w], off(b)) for w, b in self.chips.items() if b.isChecked()]
        out += [(0, f"ohne {k}-Linie", free(b)) for k, b in self.lines.items() if b.banned]
        out += [(0, f"ohne {products.FORMS[k]}", free(b)) for k, b in self.forms.items() if b.banned]
        out += [(page.get(w, 2), f"ohne {WORDS[w]}".replace("ohne Ohne ", "nicht ohne "), free(b)) for w, b in self.chips.items() if b.banned]
        for k, c in self.limits.items():
            if c.currentIndex() > 0:
                text = c.currentText().split(" (")[0]
                out.append((1 if k == "min_mp" else 2, {"min_ir": "IR ", "max_poe": "PoE "}.get(k, "") + text, first(c)))
        lo, hi = (s.value() for s in self.angle)
        if lo or hi:
            out.append((1, f"{lo}–{hi}°" if lo and hi else f"ab {lo}°" if lo else f"bis {hi}°", self._no_angle))
        for v in reversed(catalog.levels(self.norm)):
            s = self.zones[v.px_m]
            if s.value():
                out.append((1, f"{v.name} {s.value()} m", lambda s=s: s.setValue(0)))
        return out

    def _no_angle(self):
        for s in self.angle:
            self._quiet(s, 0)
        self._edited()

    def _show_active(self):
        active = self._active()
        self.more_btn.setText(f"Filter ({len(active)})" if active else "Filter")
        self.more_btn.setProperty("active", bool(active))
        self.more_btn.style().unpolish(self.more_btn)
        self.more_btn.style().polish(self.more_btn)
        for i, name in enumerate(("Modell", "Bild, Reichweite", "Ausstattung")):
            n = sum(page == i for page, *_ in active)
            self.tabs.setTabText(i, f"{name} ({n})" if n else name)
        self.tags.clear()
        shown = active if len(active) <= self.TAGS else active[:self.TAGS - 1]
        for page, text, undo in shown:
            b = Trimmed(f"{text}  ×", undo)
            b.setProperty("tag", "ohne" if text.startswith(("ohne ", "nicht ")) else True)
            b.setToolTip(f"Filter „{text}“ entfernen")
            b.setAccessibleName(b.toolTip())
            self.tags.add(b)
        if rest := active[len(shown):]:
            w = Slot(1, align=Qt.AlignmentFlag.AlignVCenter)
            w.setText(f"und {len(rest)} weitere")
            w.setToolTip("\n".join(text for _, text, _ in rest))
            self.tags.add(w)
        self.clear_btn.setVisible(bool(active or self.text) and not self.beside)  # daneben steht er im Filterfeld
        self.clear_all.setEnabled(bool(active or self.text))

    def show_sheet(self):
        if p := self.product():
            datasheet.show(self.window(), p, self.norm)

    def _row_menu(self, pos):
        if self.list.itemAt(pos):
            m = QMenu(self)
            m.addAction("Datenblatt", self.show_sheet)
            m.exec(self.list.viewport().mapToGlobal(pos))

    def set_text(self, text: str) -> int:
        self.text = text
        return self.fill()

    def fill(self) -> int:
        current = self.product()
        base = products.search(self.text, **{k: c.currentData() for k, c in self.limits.items()}, **self._limits_set())
        if not self.series.currentData():
            self._quiet(self.series_out, False)
        self.series_out.setEnabled(bool(self.series.currentData()))
        tests = self._tests()
        hits = [p for p in base if all(t(p) for t in tests.values())]
        self._count(base, tests)
        self._show_active()
        key, title, _, down, note = next(s for s in SORTS if s[0] == self.sort.currentData())
        down = down != self.flip.isChecked()
        self.flip.setText("↓" if down else "↑")
        self.flip.setEnabled(bool(key))
        self.flip.setToolTip(("Absteigend" if down else "Aufsteigend") + ". Klicken kehrt die Reihenfolge um")
        self.flip.setAccessibleName("Reihenfolge umkehren")
        self.list.clear()
        # Bei Filter auf eine Zone steht deren Reichweite in der Zeile, bei mehreren die der strengsten
        zone = next((v for v in reversed(catalog.levels(self.norm)) if self.zones[v.px_m].value()), None)
        lo, hi = (s.value() for s in self.angle)
        for p in ordered(hits, key, self.flip.isChecked()):
            it = QListWidgetItem(icons.device_icon(p.type_key), p.name)
            it.setData(ROLE, p)
            lead = [note(p)] if note else []
            if zone and key != "weite":
                lead.append(f"{zone.name} bis {num(products.reach(p, zone.px_m, max(p.hfov[1], min(lo, hi or lo))), 0)} m")
            it.setData(ROLE + 1, ", ".join(lead))
            it.setToolTip(f"{p.name}\n{facts(p, True)}\n{details(p)}\n\nReichweite der Zonen\n{zone_reach(p, self.norm)}")
            self.list.addItem(it)
            if p == current:
                self.list.setCurrentItem(it)
        self.count.setText("1 Modell" if len(hits) == 1 else f"{len(hits)} Modelle")
        self.more_count.setText(self.count.text())
        self.hits.setCurrentWidget(self.list if hits else self.none)
        for x in self.findChildren(FieldReset):
            x.sync()
        self.filled.emit()
        return len(hits)

    def select(self, name: str = ""):
        """Modell markieren, sonst das erste."""
        rows = range(self.list.count())
        i = next((r for r in rows if self.list.item(r).data(ROLE).name == name), 0)
        self.list.setCurrentRow(i)
        self.list.scrollToItem(self.list.currentItem(), QAbstractItemView.ScrollHint.PositionAtCenter)

    def product(self) -> products.Product | None:
        it = self.list.currentItem()
        return it.data(ROLE) if it else None
