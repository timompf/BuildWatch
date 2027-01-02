"""Rechte Seite: Eigenschaften der Auswahl, des Plans und des Projekts."""
from __future__ import annotations

import math

from PySide6.QtCore import Qt, QTimer, Signal
from PySide6.QtWidgets import QCheckBox, QHBoxLayout, QMessageBox, QScrollArea, QSlider, QStackedWidget, QToolButton, QVBoxLayout, QWidget

from .. import calc, catalog, coverage, floors, heads, layers, limits, naming, optics, power, products, racks, shapes, trees
from ..model import Cable, Device, Floor, Note, Obstacle, Zone, floors_of
from . import datasheet, details, floorbar, picking, theme, zonehelp
from .devices import facts
from .doc import Doc
from .render import num
from .widgets import MIXED, Combo, Fold, Form, IntSpin, Levels, Slot, button, cells, fixed_scroll, label

RESOLUTIONS = [(1920, 1080, "2 MP (1920 × 1080)"), (2560, 1440, "4 MP (2560 × 1440)"), (2688, 1520, "4 MP (2688 × 1520)"),
               (2880, 1620, "5 MP (2880 × 1620)"), (2960, 1668, "5 MP (2960 × 1668)"), (3200, 1800, "6 MP (3200 × 1800)"),
               (3840, 2160, "8 MP / 4K (3840 × 2160)"), (4000, 3000, "12 MP (4000 × 3000)"), (2992, 2992, "9 MP Fisheye (2992 × 2992)"),
               (4096, 1800, "7 MP Panorama (4096 × 1800)"), (1280, 720, "1 MP (1280 × 720)")]


class Page(QScrollArea):
    """Rollende Seite aus Formularen, die sich mit jeder Änderung auffrischt."""

    def __init__(self, doc: Doc):
        super().__init__()
        self.doc = doc
        self.setWidgetResizable(True)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)  # sonst ein leerer Halt beim Tabben, die Felder rollen von selbst ins Bild
        fixed_scroll(self)
        self.forms: list[Form] = []
        self._refresh = []

    def _form(self, targets) -> Form:
        f = Form(self.doc.touch)
        f.targets = targets
        self.forms.append(f)
        return f

    def refresh(self):
        for f in self.forms:
            f.refresh()
        for r in self._refresh:
            r()

    def _section(self, text):
        self.box.addWidget(label(text, "section"))

    def _fold(self, title, hint=None, open_=False) -> QVBoxLayout:
        f = Fold(title, open_, hint)
        self.box.addWidget(f)
        self._refresh.append(f.refresh)
        return f.box

    def _build(self, fill, at: int):
        """Baut die Seite mit `fill` neu auf und rollt an die Stelle `at`."""
        self.forms, self._refresh = [], []
        body = QWidget()
        body.setObjectName("side")
        self.box = QVBoxLayout(body)
        self.box.setContentsMargins(16, 16, 16, 16)
        self.box.setSpacing(8)
        fill()
        self.box.addStretch()
        self.setWidget(body)
        self.refresh()
        body.adjustSize()
        self.verticalScrollBar().setValue(at)


class ProjectPage(Page):
    """Reiter „Projekt“: alles, was für das ganze Projekt gilt, unabhängig von der Auswahl im Plan."""
    # Abschnitt: Stichwörter, unter denen ihn die Funktionssuche findet
    SECTIONS = {"Bewertung": "Norm Zielhöhe Nachtansicht", "Speicher und Kabel": "Speicherdauer Kabelreserve Aufzeichnung",
                "Netzausfall": "Überbrückung Akku Batterie Notstrom Stunden Alarmdauer",
                "Hinweisschild": "Nutzung Bundesland Datenschutz", "Notizen": "Ausgabe Anhang", "Änderungsstand": "Revision Version",
                "Varianten": "Kopie Alternative", "Fotos der Begehung": "Bilder", "Preise für Material": "Kosten Zubehör"}

    def __init__(self, doc: Doc):
        super().__init__(doc)
        doc.replaced.connect(self.rebuild)
        doc.changed.connect(self.refresh)
        self.rebuild()

    def rebuild(self):
        self._build(self._fill, self.verticalScrollBar().value())

    def open_section(self, title: str = ""):
        """Klappt einen Abschnitt auf und zeigt ihn, ohne Titel das erste Feld."""
        fold = next((f for f in self.widget().findChildren(Fold) if f.title == title), None)
        if not fold:
            self.verticalScrollBar().setValue(0)
            self.first.setFocus(Qt.FocusReason.ShortcutFocusReason)
            return
        fold.head.setChecked(True)
        fold.head.setFocus(Qt.FocusReason.ShortcutFocusReason)
        QTimer.singleShot(0, fold, lambda: self.verticalScrollBar().setValue(fold.y()))  # die Höhe steht erst nach dem Aufklappen fest

    def _fill(self):
        p, st = self.doc.project, self.doc.project.settings
        self.box.addWidget(label("Projekt", "heading"))
        f = self._form([p])
        self.first = f.text("Name", "name")
        f.text("Projektnummer", "number")
        f.text("Kunde", "customer")
        f.text("Adresse", "address")
        f.text("Bearbeiter", "author")
        f.long_text("Notiz", "note")
        self.box.addLayout(f)
        box = self._fold("Bewertung", lambda: catalog.NORMS[st.norm][0], True)
        f = self._form([st])
        old = st.norm

        def norm_changed(_):
            nonlocal old
            catalog.change_norm(p, old, st.norm)
            old = st.norm
        f.choice("Norm", "norm", [(k, v[0]) for k, v in catalog.NORMS.items()], after=norm_changed)
        f.number("Zielhöhe", "target_h", 0, 10, 0.1, 2, "m", tip="Höhe, in der eine Person erfasst werden soll, meist das Gesicht")
        f.addRow(aim := Slot(2))
        aim.setText("Gilt ab dem Boden des Geschosses, auf dem das Ziel steht, im Freien ab Gelände.")
        f.check("Nachtansicht", "night", tip="Sichtweite höchstens bis zur IR-Reichweite. Glas spiegelt das IR-Licht und sperrt.")
        box.addLayout(f)
        box = self._fold("Speicher und Kabel", lambda: f"{num(st.retention_days, 0 if st.retention_days % 1 == 0 else 1)} Tage, {st.cable_reserve:.0f} %")
        f = self._form([st])
        f.number("Speicherdauer", "retention_days", 0.5, 365, 1, 1, "Tage",
                 tip="Übliche Obergrenze der Datenschutzbehörden: 72 Stunden, in Niedersachsen 48 Stunden")
        f.number("Kabelreserve", "cable_reserve", 0, 100, 5, 0, "%")
        box.addLayout(f)
        box = self._fold("Netzausfall", lambda: f"Brand {num(st.fire_hours, 0)} h, Einbruch {num(st.intrusion_hours, 0)} h")
        f = self._form([st])
        f.number("Brand", "fire_hours", 0, 240, 1, 0, "h", tip="Überbrückung der Brandmeldeanlage. DIN VDE 0833-2: 72 h, mit Störungsweiterleitung und Instandhaltung 30 h, mit Ersatzstrom 4 h")
        f.number("Brand, Alarm", "fire_alarm_min", 0, 240, 5, 0, "min", tip="Danach muss der Akku die Alarmierung so lange versorgen")
        f.number("Einbruch", "intrusion_hours", 0, 240, 1, 0, "h", tip="Überbrückung der Einbruchmeldeanlage, je nach VdS-Klasse und Auftrag")
        f.number("Einbruch, Alarm", "intrusion_alarm_min", 0, 240, 1, 0, "min")
        box.addLayout(f)
        details.sign(self)
        details.notes_fold(self)
        details.revisions(self)
        details.variants(self)
        details.photos(self, None)
        details.prices(self)


class Inspector(Page):
    """Reiter „Eigenschaften“: Auswahl im Plan, ohne Auswahl der Plan und sein Geschoss."""
    save_template = Signal(object)
    measure_scale = Signal()
    detect_scale = Signal()
    find_walls = Signal()
    pick_product = Signal()
    project_asked = Signal()
    extend_line = Signal()
    step_asked = Signal(int)  # zum nächsten (1) oder vorigen (-1) Gerät gleicher Art

    def __init__(self, doc: Doc):
        super().__init__(doc)
        self._shown = None
        doc.selection_changed.connect(self.rebuild)
        doc.replaced.connect(self.rebuild)
        doc.floor_changed.connect(self.rebuild)
        doc.point_changed.connect(self.refresh)
        doc.changed.connect(self.refresh)
        self.rebuild()

    def _fold(self, title, hint=None, open_=False):
        # Eckwerte stammen vom ersten Gerät, für mehrere wären sie falsch
        return super()._fold(title, hint if len(self.doc.selected()) < 2 else None, open_)

    def _device_head(self, d):
        """Überschrift mit Knöpfen zum vorigen und nächsten Gerät gleicher Art."""
        row = QHBoxLayout()
        row.setSpacing(4)
        row.addWidget(label(catalog.get(d.type).label, "heading"), 1)
        at = label("", "muted")
        row.addWidget(at)
        buttons = []
        for text, tip, by in (("‹", "Voriges Gerät (Umschalt+F8)", -1), ("›", "Nächstes Gerät (F8)", 1)):
            b = QToolButton()
            b.setText(text)
            b.setToolTip(tip)
            b.setAccessibleName(tip)
            b.setFixedSize(28, 28)
            b.setProperty("step", True)
            # Erst nach dem Klick springen, der Wechsel baut diese Seite neu auf
            b.clicked.connect(lambda _=0, by=by: QTimer.singleShot(0, self, lambda: self.step_asked.emit(by)))
            row.addWidget(b)
            buttons.append(b)
        self.box.addLayout(row)

        def show():
            ids = [e.id for e in naming.peers(self.doc.project, d)]
            at.setText(f"{ids.index(d.id) + 1} von {len(ids)}" if d.id in ids else "")
            for b in buttons:
                b.setEnabled(len(ids) > 1)
        self._refresh.append(show)

    def rebuild(self):
        sel = self.doc.selected()
        shown = {(type(e).__name__, (catalog.get(e.type).coverage or e.type) if isinstance(e, Device) else "") for e in sel}
        at = self.verticalScrollBar().value() if shown == self._shown else 0  # gleiche Art: Stelle beibehalten
        self._shown = shown
        self._build(lambda: self._fill(sel), at)

    def _fill(self, sel):
        kinds = {type(e) for e in sel}
        if not sel:
            self._plan()
        elif len(kinds) > 1:
            self.box.addWidget(label(f"{len(sel)} Elemente ausgewählt", "heading"))
            self.box.addWidget(label("Verschieben, duplizieren oder löschen. Eigenschaften gibt es für Elemente gleicher Art.", "muted", True))
        else:
            {Device: self._device, Obstacle: self._obstacle, Zone: self._zone, Cable: self._cable,
             Note: self._note}[kinds.pop()](sel)
            if len(sel) == 1 and shapes.editable(sel[0]):
                self._points(sel[0])
        if sel:
            self._floor_choice(sel)
            camera = len(sel) == 1 and isinstance(sel[0], Device) and catalog.get(sel[0].type).coverage == "camera"
            self.box.addSpacing(8)
            self.box.addLayout(cells(button("Duplizieren", lambda: self.doc.duplicate(self.doc.selected(), 24)), button("Löschen", self.delete),
                                     button("Als Vorlage", lambda: self.save_template.emit(sel[0])) if camera else None))

    def _floor_choice(self, sel):
        s = self.doc.sheet
        w = Combo()
        for id_, name in [("", s.ground)] + [(f.id, f.name) for f in s.floors]:
            w.addItem(name, id_)
        w.setPlaceholderText(MIXED)
        w.setCurrentIndex(w.findData(sel[0].floor) if len({e.floor for e in sel}) == 1 else -1)
        w.setAccessibleName("Geschoss")
        # Erst nach dem Klick umhängen, der Wechsel baut diese Seite neu auf
        w.activated.connect(lambda _: QTimer.singleShot(0, lambda id_=w.currentData(): self.doc.move_to_floor(sel, id_)))
        f = self._form(sel)
        f.row("Geschoss", w)

        def allow():
            held, built_in = self._held(sel), any(getattr(e, "rack", "") for e in sel)
            w.setEnabled(bool(s.floors) and not built_in and not held)
            w.setToolTip("Gesperrt" if held else "Eingebaute Geräte folgen ihrem Schrank" if built_in else "")
        self._refresh.append(allow)
        self.box.addSpacing(8)
        self.box.addLayout(f)
        if all(hasattr(e, "also") for e in sel):
            self._spread(sel)

    def _held(self, sel) -> bool:
        return any(layers.is_locked(self.doc.sheet, e) for e in sel)

    def _spread(self, sel):
        """Weitere Geschosse, auf denen dieselben Elemente gelten."""
        s = self.doc.sheet
        self._section("Gilt auch für")
        rest = [(id_, name) for id_, name in [("", s.ground)] + [(f.id, f.name) for f in s.floors] if len(sel) > 1 or id_ != sel[0].floor]
        if not s.floors:
            self.box.addWidget(label("Weitere Geschosse mit „+ Geschoss“ über dem Plan anlegen.", "muted", True))
            return
        part = QWidget()
        part.setObjectName("side")
        lay = QVBoxLayout(part)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(8)
        lay.setAlignment(Qt.AlignmentFlag.AlignTop)
        checks: dict[str, QCheckBox] = {}
        for id_, name in rest:
            w = checks[id_] = QCheckBox(name or "Ohne Namen")
            w.clicked.connect(lambda _, id_=id_, w=w: QTimer.singleShot(0, lambda on=w.isChecked(): self.doc.spread(sel, id_, on)))
            lay.addWidget(w)
        area = QScrollArea()  # mehr als vier Geschosse rollen
        area.setWidgetResizable(True)
        area.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        fixed_scroll(area)
        area.setFixedHeight(min(len(rest), 4) * 28)
        area.setWidget(part)
        self.box.addWidget(area)
        hint = Slot(3)
        self.box.addWidget(hint)

        def show():
            ground = all(getattr(e, "kind", "") == "building" and "" in floors_of(e) for e in sel)
            for id_, w in checks.items():
                n = sum(id_ in floors_of(e) for e in sel)
                w.setTristate(0 < n < len(sel))
                w.setCheckState(Qt.CheckState.Checked if ground or n == len(sel) else Qt.CheckState.PartiallyChecked if n else Qt.CheckState.Unchecked)
                w.setEnabled(not (ground and id_) and not all(e.floor == id_ for e in sel) and not self._held(sel))
                w.setToolTip("Gesperrt" if self._held(sel) else "")
            hint.setText(f"Gebäude auf „{s.ground}“ wirken ohnehin auf jedem Geschoss: innen als Außenwand, auf Balkon und Dach mit ihrer Resthöhe." if ground else
                         "Es bleibt ein Element, Änderungen wirken überall. Die Abdeckung zählt je Geschoss mit dessen Kameras." if isinstance(sel[0], Zone) else
                         "Es bleibt ein Element, Änderungen wirken überall." + (" Die Höhe zählt je Geschoss ab dessen Fußboden." if isinstance(sel[0], Obstacle) else ""))
        self._refresh.append(show)

    def _floor(self, s):
        """Eigenschaften des gewählten Geschosses. Die unterste Ebene hat dieselben Zeilen, dort ist nur der Name frei."""
        g = s.floor(self.doc.floor)
        self._section("Geschoss")
        name = self._form([g or s])
        name.text("Name", "name" if g else "ground", tip="" if g else "Name der Ebene, auf der die Gebäude stehen, sonst „Außen“")
        self.box.addLayout(name)
        f = self._form([g or Floor(base=0.0, indoor=False)])
        base = f.number("Fußboden", "base", -50, 300, 0.1, 2, "m", tip="Montagehöhen, Wandhöhen und die Zielhöhe auf diesem Geschoss zählen ab hier")
        above = Slot(2)
        f.addRow(above)
        kind = f.choice("Art", "indoor", [(True, "Innenraum"), (False, "Balkon, Terrasse, Dach" if g else "Gelände")])
        for w in (base, kind):
            w.setEnabled(g is not None)
        self.box.addLayout(f)
        hint = Slot(3)
        self.box.addWidget(hint)

        def show():
            above.setText("Gelände ist 0,00 m. Alle Höhen auf dieser Ebene zählen ab hier." if not g else
                          f"{floors.ground_text(g.base)}. Alle Höhen auf diesem Geschoss zählen ab seinem Fußboden.")
            if not g:
                hint.setText("Unterste Ebene, hier stehen die Gebäude. Räume, Etagen und Balkone mit „+ Geschoss“ über dem Plan anlegen.")
                return
            area = any(o.kind == "area" and g.id in floors_of(o) for o in s.obstacles)
            hint.setText("Der Sichtbereich endet am Rand der gezeichneten Fläche." if area else
                         "Der Umriss des Gebäudes begrenzt den Raum. Innenwände auf diesem Geschoss mit „Wand“ zeichnen." if g.indoor else
                         "Mit „Fläche“ den Balkon oder die Terrasse umfahren. Ohne Fläche reicht der Sichtbereich ins Freie.")
        self._refresh.append(show)
        drop = button("Geschoss löschen …", lambda: QTimer.singleShot(0, lambda: floorbar.remove(self, self.doc, g.id)))
        drop.setEnabled(g is not None)
        self.box.addWidget(drop)

    def delete(self):
        s, sel = self.doc.sheet, self.doc.free(self.doc.selected())
        inside = [d for d in racks.with_contents(s, sel) if d not in sel]
        loose = self.doc.free(inside)
        full = {d.rack for d in inside if d not in loose}  # mit gesperrtem Inhalt bleibt auch der Schrank
        sel = [e for e in sel if e.id not in full]
        inside = [d for d in loose if d.rack not in full]
        ids = {e.id for e in sel}
        if not ids:
            return
        if inside:
            keep = self._ask_contents(inside)
            if keep is None:
                return
            racks.take_out(s, inside) if keep else ids.update(d.id for d in inside)
        s.remove(ids)
        self.doc.select([])
        self.doc.touch()
        self.doc.commit()

    def _ask_contents(self, inside) -> bool | None:
        """Was mit dem Inhalt eines Schranks geschieht, der gelöscht wird: behalten, mitlöschen oder abbrechen (None)."""
        box = QMessageBox(QMessageBox.Icon.Question, "Schrank löschen", "Im Schrank stecken noch: " + ", ".join(d.name for d in inside) + ".", parent=self)
        keep = box.addButton("Geräte in den Plan stellen", QMessageBox.ButtonRole.AcceptRole)
        drop = box.addButton("Mitlöschen", QMessageBox.ButtonRole.DestructiveRole)
        box.addButton("Abbrechen", QMessageBox.ButtonRole.RejectRole)
        box.setDefaultButton(keep)
        box.exec()
        return {keep: True, drop: False}.get(box.clickedButton())

    def _height_hint(self, f, sel, what="", zone=False):
        """Unter einem Höhenfeld: ab wo der Wert gilt und was er über Gelände ergibt. Zonen gelten in der Zielhöhe."""
        w = Slot(2)
        f.addRow(w)

        def show():
            s = self.doc.sheet
            on = list(dict.fromkeys(i for e in sel for i in floors.levels(s, e)))
            h = self.doc.project.settings.target_h if zone else sel[0].height
            lead = f"Zielhöhe {num(h, 2)} m" if zone else "Gilt"
            tops = list(dict.fromkeys(floors.ground_text(floors.base(s, i) + h) for i in on))
            if getattr(sel[0], "rack", ""):
                w.setText("Im Schrank zählt die Höhe des Schranks.")
            elif not s.floors:
                w.setText(f"{lead} ab dem Boden des Plans.")
            elif on == [""]:
                w.setText(f"{lead} ab Gelände, Ebene „{s.ground}“.")
            elif len(on) == 1:
                same = zone or all(e.height == h for e in sel)
                w.setText(f"{lead} ab Fußboden „{s.floor_name(on[0])}“." + (f"\n{what}{tops[0]}" if same else ""))
            elif not zone and any(e.height != h for e in sel):
                w.setText(f"{lead} je Element ab dem Boden seines Geschosses.")
            else:
                w.setText(f"{lead} je Geschoss ab dessen Boden.\n{what}" + " und ".join(tops))
        self._refresh.append(show)

    # --- Plan ---
    def _plan(self):
        s = self.doc.sheet
        self.box.addWidget(label("Plan", "heading"))
        if s:
            f = self._form([s])
            f.text("Name", "name")
            self.box.addLayout(f)
            info = Slot(2, "")
            self.box.addWidget(info)

            def scale_text():
                if s.m_per_px:
                    src = f" ({s.scale_source})" if s.scale_source else ""
                    info.setText(f"Maßstab: 1 Pixel = {num(s.m_per_px * 100, 2)} cm{src}\n"
                                 f"Planfläche: {num(s.width * s.m_per_px)} × {num(s.height * s.m_per_px)} m")
                    info.setObjectName("")
                else:
                    info.setText("Kein Maßstab. Ohne ihn lassen sich keine Sichtbereiche berechnen.")
                    info.setObjectName("bad")
                info.style().polish(info)
            self._refresh.append(scale_text)
            self.box.addLayout(cells(button("Maßstab anlegen", self.measure_scale.emit), button("Maßstab erkennen", self.detect_scale.emit)))
            self.box.addWidget(button("Wände im Plan erkennen", self.find_walls.emit))
            f = self._form([s])
            f.check("Plan in Graustufen", "gray")
            sl = QSlider(Qt.Orientation.Horizontal)
            sl.setRange(0, 90)
            sl.setValue(int(s.dim * 100))
            sl.setAccessibleName("Plan abblenden")
            sl.valueChanged.connect(lambda v: (setattr(s, "dim", v / 100), self.doc.touch()))
            f.row("Abblenden", sl)
            f.number("Norden", "north", -1, 359, 5, 0, "°", empty="oben, laut Karte" if s.geo else "unbekannt",
                     tip="Richtung von Norden im Plan, 0° zeigt nach oben. Damit prüft BuildWatch das Gegenlicht.")
            self.box.addLayout(f)
            self._floor(s)
        else:
            self.box.addWidget(label("Noch kein Plan geladen. Danach stehen hier Maßstab und Geschosse, nach einem Klick im Plan die Angaben zum Element.", "muted", True))
        self.box.addSpacing(8)
        self.box.addWidget(button("Projekt-Eigenschaften", self.project_asked.emit))

    # --- Geräte ---
    def _device(self, sel: list[Device]):
        d = sel[0]
        t = catalog.get(d.type)
        alike = all(catalog.get(e.type).coverage == t.coverage for e in sel)
        same = alike and (t.coverage == "camera" or all(e.type == d.type for e in sel))  # Felder eines Rekorders gehören nicht an einen Switch
        if len(sel) == 1:
            self._device_head(d)
        else:
            self.box.addWidget(label(f"{len(sel)} Geräte", "heading"))
        f = self._form(sel)
        if len(sel) == 1:
            f.text("Kennzeichen", "name")
            f.addRow(taken := Slot(1))

            def show_taken():
                same = naming.twins(self.doc.project, d)
                name = "bad" if same else "muted"
                if taken.objectName() != name:
                    taken.setObjectName(name)
                    taken.style().polish(taken)
                where = {e.id: s.place(e) for s in self.doc.project.sheets for e in s.devices}
                taken.setText("Doppelt, auch: " + "; ".join(f"{where[e.id]}, {catalog.get(e.type).label}" for e in same) if same else
                              "Im Projekt nur einmal vergeben." if d.name.strip() else "Kein Kennzeichen.")
            self._refresh.append(show_taken)
        f.text("Produkt", "product", tip="Hersteller und Modell")
        camera = same and t.coverage == "camera"
        if not camera:
            height = f.number("Montagehöhe", "height", 0, 60, 0.1, 2, "m")
            self._height_hint(f, sel)
        if d.type == "sign":
            f.text("Standort", "mount", tip="z. B. „Zaun neben dem Haupttor“. Vor dem überwachten Bereich, etwa in Augenhöhe")
        self.box.addLayout(f)
        if len(sel) == 1 and d.type == "rack":
            details.rack(self, d)
        elif all(racks.fits(e) for e in sel):
            details.rack_choice(self, f, sel)
            height.setEnabled(not d.rack)
        if camera:
            self._camera(sel)
        elif alike and t.coverage == "sector":
            self._section("Erfassungsbereich")
            f = self._form(sel)
            f.number("Ausrichtung", "bearing", 0, 359.9, 5, 1, "°").setWrapping(True)
            f.number("Winkel", "hfov", 1, 360, 5, 0, "°")
            f.number("Reichweite", "range_m", 0.5, 200, 1, 1, "m")
            f.check("Bereich anzeigen", "show_area")
            self.box.addLayout(f)
        if not same:
            self.box.addWidget(label("Verschiedene Gerätearten. Weitere Angaben gibt es für Geräte gleicher Art.", "muted", True))
        if same and not camera:
            details.model_box(self, sel)
            details.hardware_box(self, sel)
            details.power_box(self, sel)
        if same:
            details.connection(self, sel, camera)
            if d.type != "sign":
                details.identity(self, sel)
            if len(sel) == 1:
                details.photos(self, d)
        details.note(self, sel)
        powered = d.type != "sign"
        box = self._fold("Technik und Kosten" if powered else "Kosten", lambda: ", ".join(t for t in (
            f"{num(d.poe_w, 0 if d.poe_w % 1 == 0 else 1)} W" if powered else "", f"{num(d.price, 2)} €" if d.price else "") if t) or "offen", not camera)
        f = self._form(sel)
        if powered:
            f.number("Leistung (PoE)", "poe_w", 0, 200, 1, 1, "W")
        if powered and not camera:
            f.number("Leistung am Netz", "mains_w", 0, 5000, 5, 0, "W", tip="Ohne die Geräte, die über PoE versorgt werden")
        f.number("Preis", "price", 0, 99999, 10, 2, "€")
        box.addLayout(f)

    def _move_inside(self, sel):
        """Kameras auf den ersten Innenraum legen, notfalls einen anlegen."""
        s = self.doc.sheet
        room = next((f for f in s.floors if f.indoor), None)
        if not room:
            room = self.doc.add_floor(*floors.PRESETS[0])
        self.doc.move_to_floor(sel, room.id)

    def _camera(self, sel: list[Device]):
        d = sel[0]

        multi = all(len(e.heads) > 1 for e in sel)
        head = self.doc.head if multi and len(sel) == 1 and (self.doc.head or 0) < len(d.heads) else None
        aims = [t for e in sel for t in heads.targets(e, head)] if multi else sel  # ein Sensor grenzt seine Werte selbst ein
        eye = aims[0]

        def from_focal(c):
            if isinstance(c, Device):
                if c.head_hfov:
                    c.focal = heads.view(c, 0).focal
                else:
                    products.set_focal(c, c.focal)

        def from_angle(c):
            if isinstance(c, Device):
                products.set_hfov(c, c.hfov)

        def fit_in(c):
            if isinstance(c, Device):
                limits.clamp(c)

        prod = products.find(d.product)
        spec = Slot(2)
        models = list(dict.fromkeys(e.product for e in sel))
        spec.setText("Verschiedene Modelle: " + ", ".join(m.removeprefix("Axis ") or "ohne Modell" for m in models) if len(models) > 1 else
                     facts(prod, True) if prod else "Noch kein Axis-Modell gewählt.")
        self.box.addWidget(spec)
        sheet_btn = button("Datenblatt", lambda: (p := products.find(d.product)) and datasheet.show(self.window(), p, self.doc.project.settings.norm))
        sheet_btn.setToolTip("Was das Modell kann, was sich verstellen lässt und wie das den Sichtbereich ändert")
        self.box.addLayout(cells(button("Modell wechseln …" if prod else "Axis-Modell wählen …", self.pick_product.emit), sheet_btn))
        fit = Slot(3, "")
        self.box.addWidget(fit)
        fit_btn = button("An Datenblatt anpassen", lambda: self._conform(sel))
        fit_btn.setToolTip("Übernimmt die Grenzen des Modells. Lage, Ausrichtung und Höhe bleiben")
        self.box.addWidget(fit_btn)
        fields: dict[str, QWidget] = {}  # was das Modell sperren oder begrenzen kann

        def show_limits():
            """Sperrt, was das Modell nicht kann, und zieht die Bereiche nach. Gespeicherte Werte bleiben sichtbar, auch unmögliche."""
            p = products.find(d.product)
            sheet_btn.setEnabled(p is not None and len(models) == 1)
            bad = list(dict.fromkeys(t for e in sel for t in limits.deviations(e)))
            old = any(limits.outdated(e) for e in sel)
            fit.setText("Ohne Axis-Modell sind alle Werte frei einstellbar." if not p else
                        "Laut Datenblatt nicht möglich:\n" + "; ".join(bad) if bad else
                        "Gerät aus einem älteren Projekt: Senkrechter Winkel und Montage folgen noch nicht dem Datenblatt." if old else
                        "Alle Werte passen zum Datenblatt. Was das Modell nicht kann, ist gesperrt.")
            fit.setObjectName("bad" if bad else "muted")
            fit.style().polish(fit)
            fit_btn.setEnabled(bool(bad) or old)
            why_not = {k: v for e in sel for k, v in limits.locks(e).items()}
            if head is not None:
                why_not |= limits.head_locks(d)
            if eye.tilt_auto:
                why_not.setdefault("tilt", "Folgt der Reichweite. Zum Einstellen „Neigung automatisch“ abwählen")
            for key, w in fields.items():
                if w.property("tip") is None:
                    w.setProperty("tip", w.toolTip())
                w.setEnabled(key not in why_not)
                w.setToolTip(why_not.get(key) or w.property("tip"))
            if p:
                lim = limits.tilt(d if head is None else eye.view)
                span = lim or (-45, 90)
                self._span(fields["tilt"], *span, fields["tilt"].value() if eye.tilt_auto else eye.tilt)
                self._span(fields["pan_range"], 0, limits.pan_max(p), d.pan_range)
                self._span(fields["fps"], 1, p.spec.fps or 120, d.fps)
                fields["tilt"].setToolTip(fields["tilt"].toolTip() + (f"\nMöglich {num(span[0], 0)}° bis {num(span[1], 0)}°" if lim else ""))
                if head is not None and (way := limits.turn(d, head)):
                    a, b = ((d.bearing + way[0] + v) % 360 for v in way[1:])
                    fields["bearing"].setToolTip(fields["bearing"].toolTip() + f"\nMöglich im Uhrzeigersinn von {num(a, 0)}° bis {num(b, 0)}°")
        self._section("Reichweite" if len(sel) == 1 else f"Reichweite von {d.name or 'der ersten Kamera'}")
        bars = Levels()
        self.box.addWidget(bars)
        info = Slot(3)
        self.box.addWidget(info)
        inside = button("Innenraum anlegen und Kamera dorthin", lambda: QTimer.singleShot(0, lambda: self._move_inside(sel)), primary=True)
        why = button("Was bedeuten die Zonen?", lambda: zonehelp.show(self.window(), self.doc.project.settings.norm))
        why.setProperty("link", True)
        below = QStackedWidget()  # beide Knöpfe teilen sich eine Zelle
        below.setFixedHeight(theme.ROW)
        cell = QWidget()
        row = QHBoxLayout(cell)
        row.setContentsMargins(0, 0, 0, 0)
        row.addWidget(why)
        row.addStretch()
        below.addWidget(cell)
        below.addWidget(inside)
        self.box.addWidget(below)

        def show_reach():
            sheet, st = self.doc.sheet, self.doc.project.settings
            cov = self.doc.coverages().get(d.id) if sheet else None
            far, text = {}, ""

            def eyes(c):
                """Sensoren, um die es geht, mit ihrem Sichtbereich."""
                pairs = list(zip(heads.views(d), c.heads)) if c.heads else [(d, c)]
                return pairs if head is None else [pairs[head]]

            def collect(c, drop):
                """Weiteste Entfernung je Stufe, bei mehreren Sensoren die des besten."""
                for lev in catalog.levels(st.norm):
                    gs = [(coverage.ground(optics.distance_for(lev.px_m, v.res_w, v.hfov, v.lens), v.height + drop - st.target_h), e) for v, e in eyes(c)]
                    if got := [min(g, e.reach) for g, e in gs if g > e.near and not e.visible.is_empty]:
                        far[lev.px_m] = max(got)
            if not sheet or not sheet.m_per_px:
                text = "Der Sichtbereich erscheint, sobald der Plan einen Maßstab hat."
            elif floors.in_building(sheet, d):
                text = "Die Kamera steht im Gebäude, aber auf der Ebene „%s“. Dort ist das Gebäude ein geschlossener Block." % sheet.ground
            elif cov and cov.below and cov.visible.is_empty:
                text = f"Auf „{sheet.floor_name(d.floor)}“ nichts im Bild, Werte für unten."
                k, c = next(iter(cov.below.items()))  # das tiefste Geschoss
                collect(c, sheet.floor(d.floor).base - (sheet.floor(k).base if k else 0.0))
            elif not cov or eyes(cov)[0][1].visible.is_empty and (head is not None or cov.visible.is_empty):
                text = "Kein Ziel in dieser Höhe im Bild. Neigung, Montagehöhe oder IR-Reichweite prüfen."
            else:
                collect(cov, 0.0)
                c = cov if head is None else cov.heads[head]
                text = ("" if head is None else f"Sensor {head + 1}: ") + f"Sichtbar ab {num(c.near)} m bis {num(c.reach)} m, {c.visible.area:.0f} m²"
                if st.night and d.ir_m is None:
                    text += "\nIR-Reichweite unbekannt, Nacht nicht begrenzt."
            if cov and cov.below:
                text += "\nDarunter: " + ", ".join(f"{sheet.floor_name(k)} {c.visible.area:.0f} m²" for k, c in cov.below.items())
            if cov and any(not c.visible.is_empty and limits.tilt_stops(v, c.tilt, c.reach, st.target_h) for v, c in eyes(cov)):
                text += "\nFlacher lässt sich das Modell nicht neigen." + (" An der Wand reicht es weiter." if d.mounting == "decke" else "")
            bars.set_rows([(lev.name.split(" (")[0], lev.color, far.get(lev.px_m)) for lev in reversed(catalog.levels(st.norm))])
            info.setText(text)
            below.setCurrentIndex(int(bool(sheet) and floors.in_building(sheet, d)))
        self._refresh.append(show_reach)

        self._section("Blickfeld")
        if multi:
            self._sensors(sel, head)
        f = self._form(sel)
        f.special = {"hfov": aims} | ({"bearing": aims} if head is not None else {})
        turn = f.number("Ausrichtung", "bearing", 0, 359.9, 5, 1, "°", tip="0° zeigt im Plan nach oben" + (". Dreht das ganze Gerät" if multi and head is None else ""))
        turn.setWrapping(True)
        lo, hi = (d.zoom[3], d.zoom[2]) if d.zoom else (1, 360)
        ang = f.number("Öffnungswinkel", "hfov", lo, hi, 1, 1, "°", after=from_angle, tip="Waagerechter Bildwinkel")
        f.number("Montagehöhe", "height", 0, 60, 0.1, 2, "m")
        self._height_hint(f, sel)
        f.check("Sichtbereich anzeigen", "show_area")
        self.box.addLayout(f)

        details.task(self, sel)
        box = self._fold("Objektiv und Neigung", lambda: f"{num(eye.focal)} mm, {num(tilt.value(), 0)}°")
        f = self._form(sel)
        f.special = dict.fromkeys(("focal", "tilt", "tilt_auto"), aims)
        lo, hi = (d.zoom[0], d.zoom[1]) if d.zoom else (0.8, 300)
        foc = f.number("Brennweite", "focal", lo, hi, 0.1, 2, "mm", after=from_focal)
        lock = f.check("Winkel laut Datenblatt festhalten", "fov_locked", tip="Brennweite und Sensor ändern den Winkel dann nicht mehr")
        mount = f.choice("Montage an", "mounting", list(limits.MOUNTS.items()), after=limits.clamp, tip="Bestimmt bei Kuppeln, wie flach sich die Kamera neigen lässt")
        auto = f.check("Neigung automatisch", "tilt_auto", after=fit_in, tip="Oberer Bildrand trifft das Ende der Reichweite")
        tilt = f.number("Neigung", "tilt", -45, 90, 1, 1, "°", after=fit_in, tip="Nach unten, 90° blickt senkrecht nach unten")

        def show_tilt():
            cov = self.doc.coverages().get(d.id)
            if eye.tilt_auto and cov:
                tilt.blockSignals(True)
                tilt.setValue(cov.heads[head or 0].tilt if cov.heads else cov.tilt)
                tilt.blockSignals(False)
        self._refresh.append(show_tilt)
        pan = f.number("Schwenkbereich", "pan_range", 0, 360, 10, 0, "°", after=limits.clamp, tip="Bereich, den die Kamera im Betrieb abfährt. Nur für PTZ-Kameras, sonst 0")
        fields |= dict(bearing=turn, hfov=ang, focal=foc, fov_locked=lock, mounting=mount, tilt_auto=auto, tilt=tilt, pan_range=pan)
        box.addLayout(f)

        box = self._fold("Grenzen der Reichweite", lambda: ", ".join(
            ([f"höchstens {num(d.range_m)} m"] if d.range_m else [])
            + ["IR unbekannt" if d.ir_m is None else f"IR {num(d.ir_m, 0)} m" if d.ir_m else "ohne IR"]))
        f = self._form(sel)
        f.number("Reichweite", "range_m", 0, 1000, 1, 1, "m", empty="automatisch",
                 tip="Automatisch: bis zur niedrigsten Qualitätsstufe")
        fields["ir_m"] = f.number("IR-Reichweite", "ir_m", -1, 500, 5, 0, "m", empty="nicht angegeben",
                 tip="0 bedeutet keine Beleuchtung. Ohne Angabe zeigt die Nachtansicht die volle Reichweite.")
        box.addLayout(f)

        box = self._fold("Bild", lambda: f"{d.res_w} × {d.res_h}")
        f = self._form(sel)
        res = [(w, h, n) for w, h, n in RESOLUTIONS]
        if (d.res_w, d.res_h) not in [(w, h) for w, h, _ in res]:
            res.insert(0, (d.res_w, d.res_h, f"{d.res_w} × {d.res_h}"))
        if prod and prod.res not in [(w, h) for w, h, _ in res]:
            res.insert(0, (*prod.res, f"{prod.res[0]} × {prod.res[1]}"))
        size = f.choice("Auflösung", "resolution", [((w, h), n) for w, h, n in res])

        def show_sizes():
            p = products.find(d.product)
            for n, (w, h, _) in enumerate(res):  # Unmögliche bleiben sichtbar, aber nicht wählbar
                size.model().item(n).setEnabled(not p or limits.resolution_ok(p, w, h))
        self._refresh.append(show_sizes)
        fields["sensor"] = f.choice("Sensor", "sensor", [(k, f"{k}, {num(v, 2)} mm breit") for k, v in optics.SENSORS.items()], after=from_focal)
        fields["lens"] = f.choice("Objektiv", "lens", [("rect", "Normal"), ("ftheta", "Fisheye / Panorama")])
        box.addLayout(f)

        box = self._fold("Aufzeichnung", lambda: f"{d.fps} B/s, {num(calc.bitrate_mbit(d))} Mbit/s")
        f = self._form(sel)
        fields["fps"] = f.integer("Bildrate", "fps", 1, 120, 5, "B/s", after=limits.clamp)
        f.choice("Codec", "codec", [(k, k) for k in calc.CODECS])
        rate = f.number("Datenrate", "bitrate", 0, 200, 0.5, 1, "Mbit/s", empty="automatisch",
                        tip="Für das ganze Gerät, bei Mehrfachkameras über alle Sensoren")
        f.number("Aufnahmezeit", "record_share", 0, 100, 10, 0, "%", tip="Anteil des Tages, zum Beispiel bei Aufnahme nur nach Bewegung")
        box.addLayout(f)
        self._refresh.append(lambda: rate.setSpecialValueText(f"geschätzt {num(calc.bitrate_mbit(d))} Mbit/s") if d.bitrate is None else None)
        fields["audio"] = details.recording(self, box, sel)
        self._refresh.append(show_limits)
        details.lpr(self, sel)
        details.site(self, sel)
        details.accessories(self, sel)

    def _sensors(self, sel, head):
        """Auswahl des Sensors, den die Felder darunter betreffen, und der Stand aller Sensoren."""
        d, n = sel[0], len(sel[0].heads)
        pick = Combo()
        for i, text in enumerate(["Alle gemeinsam", *(f"Sensor {k + 1}" for k in range(n))] if len(sel) == 1 else ["Alle gemeinsam"]):
            pick.addItem(text, i - 1)
        pick.setCurrentIndex(0 if head is None else head + 1)
        pick.setEnabled(len(sel) == 1)
        pick.setAccessibleName("Einstellen")
        pick.setToolTip("Welchen Sensor Ausrichtung, Winkel, Brennweite und Neigung betreffen.\nIm Plan die Nummer am Gerät anklicken oder ziehen")
        # Erst nach dem Klick umschalten, der Wechsel baut diese Seite neu auf
        pick.activated.connect(lambda i: QTimer.singleShot(0, lambda: self.doc.pick_head(i - 1 if i else None)))
        f = self._form(sel)
        f.row("Einstellen", pick)
        self.box.addLayout(f)
        state = Slot(n)
        self.box.addWidget(state)
        back = button("Sensoren zurücksetzen", lambda: self._even_out(sel))
        back.setToolTip("Alle Sensoren wie Sensor 1 einstellen und in ihre Grundrichtung drehen")
        self.box.addWidget(back)

        def show():
            cov = self.doc.coverages().get(d.id) if self.doc.sheet else None
            lines = []
            for i, v in enumerate(heads.views(d)):
                lean = cov.heads[i].tilt if cov and cov.heads and v.tilt_auto else None if v.tilt_auto else v.tilt
                lines.append(f"{i + 1}: {num(v.bearing, 0)}°, Winkel {num(v.hfov, 0)}°, Neigung " + ("automatisch" if lean is None else f"{num(lean, 0)}°"))
            state.setText("\n".join(lines))
            back.setEnabled(any(heads.mixed(e) for e in sel))
        self._refresh.append(show)

    def _even_out(self, sel):
        for e in sel:
            heads.reset(e)
        self.doc.touch()
        self.doc.commit()

    def _conform(self, sel):
        for e in sel:
            limits.conform(e)
        self.doc.touch()
        self.doc.commit()
        QTimer.singleShot(0, self.rebuild)

    @staticmethod
    def _span(w, lo, hi, v):
        """Bereich eines Zahlenfelds setzen. Ein gespeicherter Wert außerhalb bleibt stehen, bis jemand ihn ändert."""
        if getattr(w, "typing", False):
            return
        whole = round if isinstance(w, IntSpin) else float
        w.blockSignals(True)
        w.setRange(whole(min(lo, v)), whole(max(hi, v)))
        w.setValue(v)
        w.blockSignals(False)

    # --- Übriges ---
    def _points(self, e):
        """Punkte der Form: Stand des gewählten Punkts und was sich damit tun lässt."""
        self._section("Punkte")
        info = Slot(3)
        self.box.addWidget(info)
        more, less = button("Punkt einfügen", self.doc.insert_point), button("Punkt löschen", self.doc.remove_point)
        self.box.addLayout(cells(more, less))
        line = None
        if isinstance(e, Obstacle) and e.kind in ("wall", "glass", "hedge"):
            line = button("Linie weiterzeichnen", self.extend_line.emit)
            self.box.addWidget(line)

        def show():
            held, spot, mpp = self._held([e]), self.doc.point, self.doc.sheet.m_per_px
            on = not held and shapes.has(e, spot)
            all_ = shapes.spots(e)
            if held:
                info.setText("Gesperrt. Entsperren mit Strg+L.")
            elif on:
                at = shapes.ring(e, spot[0])[spot[1]]
                long = [f"{num(math.dist(at, q) * mpp, 2)} m" for q in shapes.neighbours(e, spot)] if mpp else []
                info.setText(f"Punkt {all_.index(spot) + 1} von {len(all_)} gewählt." + (f"\nAngrenzend: {' und '.join(long)}" if long else ""))
            elif len(all_) > shapes.MANY:
                info.setText(f"{len(all_)} Punkte. Zum Ändern heranzoomen, bis im Plan die Quadrate erscheinen.")
            else:
                info.setText(f"{len(all_)} Punkte. Im Plan am Quadrat ziehen verschiebt einen, das Plus setzt einen neuen.")
            more.setEnabled(not held)
            more.setToolTip("Mitten in der Seite nach dem gewählten Punkt, sonst in der längsten (Einfg)")
            less.setEnabled(on and shapes.can_remove(e, spot))
            less.setToolTip("" if less.isEnabled() else "Gesperrt" if held else
                            f"Es müssen mindestens {shapes.least(e, spot[0])} Punkte bleiben" if on else "Zuerst im Plan einen Punkt anklicken")
            if line:
                line.setEnabled(not held and shapes.extendable(e))
                line.setToolTip("" if line.isEnabled() else "Gesperrt" if held else "Nur bei offenen Linien")
        self._refresh.append(show)

    def _obstacle(self, sel):
        self.box.addWidget(label(catalog.OBSTACLES.get(sel[0].kind, "Hindernis") if len(sel) == 1 else f"{len(sel)} Hindernisse", "heading"))
        f = self._form(sel)
        name = f.text("Name", "name", tip="Steht im Reiter „Ebenen“, bei Gegenständen und Bäumen auch im Plan, bei Gebäuden in den Dokumenten")
        name.setPlaceholderText(picking.title(self.doc.sheet, sel[0]) if not sel[0].name else "")
        if any(o.kind == "area" for o in sel):
            self.box.addLayout(f)
            self.box.addWidget(label("Freie Fläche ohne Verdeckung: auf der untersten Ebene ein Innenhof im Gebäude, sonst der Boden des Geschosses.", "muted", True))
            return
        f.choice("Art", "kind", [(k, v) for k, v in catalog.OBSTACLES.items() if k != "area"])
        f.number("Höhe", "height", 0.1, 200, 0.1, 2, "m",
                 tip="Niedrige Hindernisse verdecken nur einen Teil des Bereichs dahinter")
        self._height_hint(f, sel, "Oberkante ")
        if all(trees.is_ring(o) for o in sel):
            self.box.addLayout(f)
            if mpp := self.doc.sheet.m_per_px:
                c = self._form([trees.Crown(o, mpp) for o in sel])
                c.number("Krone", "diameter", 0.5, 50, 0.5, 1, "m", tip="Durchmesser der Krone. Im Plan am Griff ziehen geht auch")
                self.box.addLayout(c)
            return
        f.check("Umriss geschlossen", "closed")
        self.box.addLayout(f)

    def _zone(self, sel):
        z = sel[0]
        lv = catalog.levels(self.doc.project.settings.norm)
        private = z.kind == "private"
        self.box.addWidget(label("Privatbereich" if private else "Überwachungszone", "heading"))
        f = self._form(sel)
        f.text("Name", "name")
        if private:
            f.check("In den Kameras maskieren", "masked", tip="Der Bereich wird aus allen Kamerabildern ausgeblendet")
        else:
            f.choice("Mindestens", "level", [(i, f"{v.name} ({num(v.px_m, 0 if v.px_m % 1 == 0 else 1)} px/m)") for i, v in enumerate(lv)],
                     after=lambda e: setattr(e, "need", None))
        self._height_hint(f, sel, zone=True)
        self.box.addLayout(f)
        res = Slot(5, "")
        self.box.addWidget(res)

        def show():
            r = next((r for r in self.doc.zone_results if r.id == z.id and r.floor == self.doc.floor), None)
            if r:
                res.setText((f"Auf „{self.doc.sheet.floor_name(r.floor)}“:\n" if z.also else "") + zone_text(self.doc, z, r))
                res.setObjectName("good" if r.ok else "bad")
                res.style().polish(res)
        self._refresh.append(show)
        if not private and len(sel) == 1:
            self._cut(z)

    def _cut(self, z):
        """Gebäude in der Zone, einzeln von ihrer Fläche abziehbar."""
        self._section("Gebäude abziehen")
        part = QWidget()
        part.setObjectName("side")
        lay = QVBoxLayout(part)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(8)
        lay.setAlignment(Qt.AlignmentFlag.AlignTop)
        none = label("Kein Gebäude in dieser Zone.", "muted")
        lay.addWidget(none)
        area = QScrollArea()  # feste Höhe, mehr Gebäude rollen
        area.setWidgetResizable(True)
        area.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        fixed_scroll(area)
        area.setFixedHeight(4 * 28)
        area.setWidget(part)
        self.box.addWidget(area)
        checks: dict[str, QCheckBox] = {}

        def put(id_, on):
            z.cut = [i for i in z.cut if i != id_] + [id_] * on
            self.doc.touch()
            self.doc.commit()

        def show():
            found = {o.id: f"{name}, {num(shape.area)} m²" for o, name, shape in floors.buildings_in(self.doc.sheet, z)}
            none.setVisible(not found)
            for id_ in [i for i in checks if i not in found]:
                w = checks.pop(id_)
                lay.removeWidget(w)
                w.deleteLater()
            for id_, text in found.items():
                w = checks.get(id_)
                if not w:
                    w = checks[id_] = QCheckBox()
                    w.setToolTip("Die Grundfläche zählt dann nicht zur Zone und nicht zur Abdeckung")
                    w.toggled.connect(lambda on, id_=id_: put(id_, on))
                    lay.addWidget(w)
                w.setText(text)
                w.blockSignals(True)
                w.setChecked(id_ in z.cut)
                w.blockSignals(False)
        self._refresh.append(show)

    def _cable(self, sel):
        c = sel[0]
        self.box.addWidget(label("Kabel", "heading"))
        f = self._form(sel)
        f.text("Name", "name")
        f.choice("Art", "kind", [(k, v[0]) for k, v in catalog.CABLES.items()])
        ends = [("", "offen")] + list(racks.labels(self.doc.project).items())
        f.choice("Von", "start", ends)
        f.choice("Nach", "end", ends)
        f.text("Verlegung", "route", tip="z. B. „Kabelkanal, Brandschott Achse C“")
        f.number("Zuschlag", "extra_m", 0, 500, 1, 1, "m", tip="Senkrechte Wege und Anschlusslängen")
        cores = f.integer("Adern je Pol", "cores", 1, 8, tip="So viele Adern tragen zusammen Plus und ebenso viele Minus. Mehr Adern senken den Spannungsabfall")
        self.box.addLayout(f)
        res = Slot(5, "")
        self.box.addWidget(res)

        def show():
            n = calc.cable_length(self.doc.sheet, c, self.doc.project.settings.cable_reserve)
            limit = catalog.CABLES.get(c.kind, ("", 0))[1]
            bad = n is not None and limit and n > limit
            lines = ["Länge erst mit Maßstab" if n is None else f"Länge mit Reserve: {num(n)} m"]
            if bad:
                lines.append(f"Über {limit:.0f} m. Switch dazwischen oder Glasfaser einplanen.")
            more, ok = power.cable_text(self.doc.project, c)
            lines += more
            bad = bad or not ok
            cores.setEnabled(c.kind in power.OHM_KM)
            res.setText("\n".join(lines))
            res.setObjectName("bad" if bad else "")
            res.style().polish(res)
        self._refresh.append(show)

    def _note(self, sel):
        head = label("", "heading")
        self.box.addWidget(head)
        f = self._form(sel[:1])
        f.long_text("Inhalt", "text")
        f.check("Notiz mit Nummer", "numbered", tip="Mit Haken: Notiz, bei der Ausgabe wahlweise im Anhang. Ohne: Beschriftung, steht immer im Plan")
        self.box.addLayout(f)
        output = details.note_output(self, self.box)

        def show():
            head.setText("Notiz" if sel[0].numbered else "Text")
            output.setEnabled(sel[0].numbered)
        self._refresh.append(show)


def zone_text(doc, z, r, sheet=None) -> str:
    names = {d.id: d.name for d in (sheet or doc.sheet).devices}
    cams = ", ".join(names.get(i, "?") for i in r.devices)
    if r.cut and not r.area:
        return f"Ohne {', '.join(r.cut)} bleibt keine Fläche übrig."
    if not r.area:
        return "Ohne Maßstab keine Auswertung."
    if z.kind == "private":
        if z.masked:
            return "Maskiert, wird nicht aufgezeichnet."
        return f"{num(r.area_seen)} m² im Bild von {cams}. Kamera drehen oder Bereich maskieren." if r.devices else "In keinem Kamerabild."
    lv = catalog.levels(doc.project.settings.norm)
    name = lv[min(z.level, len(lv) - 1)].name.split(" (")[0]
    cut = f"\nOhne {', '.join(r.cut)} ({num(r.cut_area)} m²)" if r.cut else ""
    return (f"{num(r.area)} m², davon {r.share * 100:.0f} % mit Stufe {name}\n{r.share_any * 100:.0f} % überhaupt sichtbar"
            + (f"\nKameras: {cams}" if cams else "\nKeine Kamera erfasst diese Zone.") + cut)
