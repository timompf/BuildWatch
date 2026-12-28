"""Kataloge der Brand- und Einbruchmeldetechnik, je Hersteller einer, und die Auswahl des Herstellers über allen Katalogen."""
from __future__ import annotations

import json

from PySide6.QtCore import QSettings, Qt, Signal
from PySide6.QtWidgets import QButtonGroup, QHBoxLayout, QPushButton, QStackedLayout, QVBoxLayout, QWidget

from .. import alarm, catalog
from .catalogview import CatalogView
from .filterlist import FilterList
from .render import num
from .widgets import Option, Raster, label

AXIS = "Axis"
PROOF = [("vds", "Mit VdS-Nummer", lambda m: bool(m.vds), "Eine VdS-Anerkennung ist hinterlegt"),
         ("artikel", "Mit Artikelnummer", lambda m: bool(m.article), "Eine Artikelnummer ist hinterlegt"),
         ("offen", "Nicht bestätigt", lambda m: m.remark == "unsicher", "Angaben widersprüchlich oder nicht bestätigt"),
         ("alt", "Nicht mehr lieferbar", lambda m: m.remark == "eingestellt", "Laut Hersteller eingestellt")]
NAMES = {k: name for _, group in alarm.MARKS for k, name, *_ in group} | {k: name for k, name, *_ in PROOF}
_PROOF = {k: test for k, _, test, _ in PROOF}
_ORDER = {k: i for i, k in enumerate(catalog.TYPES)}
SORTS = [
    ("", "Katalog", None, False, None),
    ("name", "Modellname", lambda m: m.model.lower(), False, None),
    ("art", "Bauart", lambda m: _ORDER[m.type_key], False, None),
    ("artikel", "Artikelnummer", lambda m: m.article or None, False, lambda m: m.article or "Art.-Nr. offen"),
    ("klasse", "VdS-Klasse", lambda m: m.vds_class or None, True, lambda m: f"Klasse {m.vds_class}" if m.vds_class else "Klasse offen"),
    ("weite", "Reichweite", lambda m: m.range_m, True, lambda m: _range(m) or "Reichweite offen"),
]


def _range(m: alarm.Model) -> str:
    return f"{num(m.range_m, 0 if m.range_m % 1 == 0 else 1)} m" if m.range_m else ""


def _has(m: alarm.Model, key: str) -> bool:
    return _PROOF[key](m) if key in _PROOF else key in alarm.marks(m)


def facts(m: alarm.Model, long: bool = False, lead: str = "") -> str:
    """Eckdaten in einer Zeile: Bauart, `lead`, Beschreibung. Nennt die Beschreibung die Bauart schon, steht sie allein."""
    known = m.label.split(",")[0].lower() in m.text.lower()  # nichts doppelt
    out = ([] if known else [m.label]) + [lead, m.text]
    if long:
        out += [f"VdS {m.vds}" if m.vds else "", f"Klasse {m.vds_class}" if m.vds_class else ""]
    return ", ".join(t for t in out if t)


class MakerView(FilterList):
    """Katalog eines Herstellers. Filter gibt es nur für das, was bei ihm vorkommt."""
    LIMITS = {"min_range": ("Reichweite", [("beliebig", 0), ("ab 10 m", 10), ("ab 15 m", 15), ("ab 25 m", 25), ("ab 50 m", 50)])}
    NONE = ("Kein Modell passt. Einen Filter entfernen oder alle zurücksetzen. Suchen lassen sich Modell, Bauart, Beschreibung, "
            "Artikelnummer und VdS-Nummer.")

    def __init__(self, maker: str, key: str = "liste", beside: bool = False, type_key: str = ""):
        """`type_key`: nur Modelle dieser Bauart, für ein Gerät im Plan. Filter werden dann nicht gespeichert."""
        self.maker, self.type_key = maker, type_key
        self.key = "" if type_key else f"katalog/{key}/{maker}"
        self.pool = [m for m in alarm.by_maker(maker) if type_key in ("", m.type_key)]
        has = lambda value: any(value(m) for m in self.pool)
        self.SORTS = [s for s in SORTS if s[0] in ("", "name", "artikel") or s[0] == "art" and not type_key
                      or s[0] == "klasse" and has(lambda m: m.vds_class) or s[0] == "weite" and has(lambda m: m.range_m)]
        self.PAGES = (() if type_key else (("Bauart", "_type_page"),)) + (("Merkmale", "_mark_page"),)
        self.LIST_NAME = f"Modelle von {maker}"
        super().__init__(beside)
        self.apply_state(self._saved())

    def _prepare(self):
        self.types: dict[str, Option] = {}
        self.classes: dict[str, Option] = {}
        self.marks: dict[str, Option] = {}

    # --- Aufbau der Filter ---
    def _option(self, group: dict, key: str, name: str, tip: str = "") -> Option:
        group[key] = b = Option(name)
        b.setToolTip(f"{tip}\n{Option.HOW}".strip())
        b.toggled.connect(lambda _: self._edited())
        return b

    def _type_page(self, box):
        flow = Raster(2, cell=26)
        for k in sorted({m.type_key for m in self.pool}, key=_ORDER.get):
            flow.add(self._option(self.types, k, catalog.get(k).label, catalog.get(k).label))
        box.addWidget(flow)

    def _mark_page(self, box):
        first = True
        for title, entries in [*((t, [(k, n, tip) for k, n, _, tip in group]) for t, group in alarm.MARKS), ("Angaben", [(k, n, tip) for k, n, _, tip in PROOF])]:
            entries = [e for e in entries if any(_has(m, e[0]) for m in self.pool)]
            if entries:
                self._title(box, title, first)
                first = False
                flow = Raster(2)
                for k, name, tip in entries:
                    flow.add(self._option(self.marks, k, name, tip))
                box.addWidget(flow)
        if found := sorted({m.vds_class for m in self.pool} - {""}):
            self._title(box, "VdS-Klasse", first)
            flow = Raster(3)
            for k in found:
                b = self._option(self.classes, k, k, f"Anerkannt für Klasse {k}")
                b.setAccessibleName(f"VdS-Klasse {k}")
                flow.add(b)
            box.addWidget(flow)
        if any(m.range_m for m in self.pool):
            box.addSpacing(4)
            row = QHBoxLayout()
            row.addWidget(self._name("Reichweite"))
            row.addWidget(self._limit("min_range"), 1)
            box.addLayout(row)
        box.addSpacing(4)
        box.addWidget(label("Merkmale stammen aus Name und Beschreibung. Fehlt eines, ist es nur nicht genannt. " + Option.HOW, "muted", True))

    # --- Merken ---
    def _groups(self) -> dict[str, dict[str, Option]]:
        return {"types": self.types, "classes": self.classes, "marks": self.marks}

    def _edited(self):
        if self.key:
            state = {g: {"an": [k for k, b in group.items() if b.isChecked()], "aus": [k for k, b in group.items() if b.banned]}
                     for g, group in self._groups().items()}
            state |= {"limits": {k: c.currentData() for k, c in self.limits.items()}, "sort": self.sort.currentData(), "flip": self.flip.isChecked()}
            QSettings().setValue(self.key, json.dumps(state))
        self.fill()

    def _saved(self) -> dict:
        """Zuletzt gespeicherter Stand, leer bei unlesbaren Angaben."""
        try:
            v = json.loads(QSettings().value(self.key, "") or "{}") if self.key else {}
            return {**{g: {s: list(dict(v.get(g, {})).get(s, [])) for s in ("an", "aus")} for g in self._groups()},
                    "limits": dict(v.get("limits", {})), "sort": str(v.get("sort") or ""), "flip": bool(v.get("flip"))}
        except (ValueError, TypeError, AttributeError):
            return {}

    def apply_state(self, v: dict):
        """Filter und Sortierung setzen, ohne sie zu speichern. Was fehlt, wird geleert, Unbekanntes bleibt weg."""
        for g, group in self._groups().items():
            for k, b in group.items():
                self._quiet(b, k in v.get(g, {}).get("an", []))
                b.banned = k in v.get(g, {}).get("aus", []) and not b.isChecked()
        for k, c in self.limits.items():
            self._quiet(c, max(c.findData(v.get("limits", {}).get(k, 0)), 0))
        self._quiet(self.sort, max(self.sort.findData(v.get("sort", "")), 0))
        self._quiet(self.flip, v.get("flip", False))
        self.fill()

    def clear(self):
        self.text = ""
        self.apply_state({"sort": self.sort.currentData(), "flip": self.flip.isChecked()})
        self._edited()
        self.reset.emit()

    # --- Treffer ---
    def facts(self, m, long: bool = False, lead: str = "") -> str:
        return facts(m, long, lead)

    def template(self, m) -> dict:
        return m.template

    def _tests(self) -> dict:
        """Gesetzte Filter. Bei Bauart und Klasse genügt ein Treffer, Merkmale und Ausschlüsse gelten alle."""
        out = {}
        if types := {k for k, b in self.types.items() if b.isChecked()}:
            out["types"] = lambda m: m.type_key in types
        if classes := {k for k, b in self.classes.items() if b.isChecked()}:
            out["classes"] = lambda m: m.vds_class in classes
        for k, b in self.marks.items():
            if b.isChecked():
                out["marks", k] = lambda m, k=k: _has(m, k)
        for g, group in self._groups().items():
            for k, b in group.items():
                if b.banned:
                    out["ohne", g, k] = lambda m, g=g, k=k: not self._is(m, g, k)
        return out

    @staticmethod
    def _is(m, group: str, key: str) -> bool:
        return m.type_key == key if group == "types" else m.vds_class == key if group == "classes" else _has(m, key)

    def _count(self, base: list, tests: dict):
        """Schreibt an jede Auswahl, wie viele Modelle sie ergibt. Ohne Treffer ist sie gesperrt."""
        fails = [(m, {k for k, t in tests.items() if not t(m)}) for m in base]
        for g, group in self._groups().items():
            for k, b in group.items():
                if b.banned:  # so viele Modelle fehlen nur wegen dieses Ausschlusses
                    n = sum(f == {("ohne", g, k)} for _, f in fails)
                else:
                    n = sum(f <= {("marks", k) if g == "marks" else g} and self._is(m, g, k) for m, f in fails)
                b.set_count(n)
                b.setEnabled(b.isChecked() or b.banned or n > 0)

    def _active(self) -> list[tuple[int, str, object]]:
        last = len(self.PAGES) - 1
        name = {"types": lambda k: catalog.get(k).label, "classes": lambda k: f"Klasse {k}", "marks": NAMES.get}
        out = [(0 if g == "types" else last, name[g](k), lambda b=b: b.setChecked(False))
               for g, group in self._groups().items() for k, b in group.items() if b.isChecked()]
        out += [(0 if g == "types" else last, f"ohne {name[g](k)}", b.nextCheckState)
                for g, group in self._groups().items() for k, b in group.items() if b.banned]
        out += [(last, f"Reichweite {c.currentText()}", lambda c=c: c.setCurrentIndex(0)) for c in self.limits.values() if c.currentIndex() > 0]
        return out

    def _line(self, m, key: str) -> tuple[list[str], str]:
        return [], "\n".join(t for t in (m.name, m.label, m.text, m.facts, f"Reichweite {_range(m)}" if m.range_m else "") if t)

    def fill(self) -> int:
        far = self.limits["min_range"].currentData() if self.limits else 0
        base = [m for m in alarm.search(self.maker, self.text) if self.type_key in ("", m.type_key) and (m.range_m or 0) >= far]
        tests = self._tests()
        self._count(base, tests)
        return self._show_hits([m for m in base if all(t(m) for t in tests.values())])


class MakerButton(QPushButton):
    """Ein Hersteller. Beim Suchen steht die Zahl der Treffer im Hinweis und, wenn bei allen Platz ist, hinter dem Namen."""

    def __init__(self, maker: str, trade: str):
        super().__init__(maker)
        self.maker, self.trade, self.n = maker, trade, None
        self.setCheckable(True)
        self.setAutoDefault(False)
        self.setProperty("maker", True)
        self.set_hits(None)

    def set_hits(self, n: int | None):
        self.n = n
        found = "" if n is None else "1 Treffer" if n == 1 else f"{n} Treffer"
        self.setToolTip(f"{self.maker}, {self.trade}" + (f"\n{found}" if found else ""))
        self.setAccessibleName(f"{self.maker}, {self.trade}")
        self.setAccessibleDescription(found)
        self.setProperty("leer", n == 0)
        self.style().unpolish(self)
        self.style().polish(self)

    def fits(self) -> bool:
        """Reicht der Platz für eine dreistellige Zahl hinter dem Namen?"""
        return self.fontMetrics().horizontalAdvance(f"{self.maker} (000)") <= self.width() - 10

    def show_hits(self, on: bool):
        self.setText(f"{self.maker} ({self.n})" if on and self.n is not None else self.maker)


class Catalogs(QWidget):
    """Alle Herstellerkataloge: oben der Hersteller, darunter sein Katalog."""
    picked = Signal(object)
    taken = Signal(object)
    reset = Signal()
    filled = Signal()

    def __init__(self, views: dict[str, FilterList], key: str = ""):
        """`key`: Unter diesem Namen bleibt der gewählte Hersteller gespeichert."""
        super().__init__()
        self.views, self.key = views, key
        self.buttons: dict[str, MakerButton] = {}
        self.group = QButtonGroup(self)  # genau einer ist gewählt, die Pfeiltasten wechseln
        self.bar = Raster(min(3, len(views)))
        self.bar.setAccessibleName("Hersteller")
        self.stack = QStackedLayout()
        for maker, view in views.items():
            trade = catalog.GROUPS["video" if maker == AXIS else alarm.MAKERS[maker][0]]
            self.buttons[maker] = b = MakerButton(maker, trade)
            self.group.addButton(b)
            self.bar.add(b)
            self.stack.addWidget(view)
            b.toggled.connect(lambda on, m=maker: on and self.show_maker(m))
            b.clicked.connect(lambda _, m=maker: self._keep(m))
            view.picked.connect(self.picked)
            view.taken.connect(self.taken)
            view.reset.connect(self.reset)
            view.filled.connect(self.filled)
        box = QVBoxLayout(self)
        box.setContentsMargins(0, 8, 0, 0)
        box.setSpacing(0)
        box.addWidget(self.bar)
        box.addLayout(self.stack, 1)
        saved = QSettings().value(key, "") if key else ""
        self.show_maker(saved if saved in views else next(iter(views)))

    @property
    def view(self) -> FilterList:
        return self.stack.currentWidget()

    @property
    def maker(self) -> str:
        return next(m for m, v in self.views.items() if v is self.view)

    def show_maker(self, maker: str):
        self.stack.setCurrentWidget(self.views[maker])
        self.buttons[maker].setChecked(True)
        for m, b in self.buttons.items():  # ein Halt für die Tabulatortaste, der gewählte Hersteller
            b.setFocusPolicy(Qt.FocusPolicy.StrongFocus if m == maker else Qt.FocusPolicy.ClickFocus)

    def _show_hits(self):
        """Zahlen bei allen Herstellern oder bei keinem."""
        on = all(b.fits() for b in self.buttons.values())
        for b in self.buttons.values():
            b.show_hits(on)

    def resizeEvent(self, e):
        super().resizeEvent(e)
        self._show_hits()

    def _keep(self, maker: str):
        if self.key:
            QSettings().setValue(self.key, maker)

    def set_text(self, text: str) -> int:
        """Sucht in allen Katalogen. Hat nur ein anderer Hersteller Treffer, zeigt er seinen Katalog."""
        hits = {maker: view.set_text(text) for maker, view in self.views.items()}
        for maker, n in hits.items():
            self.buttons[maker].set_hits(n if text.strip() else None)
        self._show_hits()
        if text.strip() and not hits[self.maker] and any(hits.values()):
            self.show_maker(next(m for m, n in hits.items() if n))
        return sum(hits.values())


def side_catalogs() -> Catalogs:
    """Alle Kataloge für die Leiste links."""
    return Catalogs({AXIS: CatalogView(), **{m: MakerView(m) for m in alarm.MAKERS}}, "katalog/hersteller")


def type_catalogs(type_key: str) -> Catalogs:
    """Kataloge der Hersteller, die eine Bauart führen."""
    return Catalogs({m: MakerView(m, beside=True, type_key=type_key) for m in alarm.MAKERS if any(x.type_key == type_key for x in alarm.by_maker(m))})
