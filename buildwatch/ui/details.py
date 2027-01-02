"""Abschnitte der rechten Seite für Aufgabe, Anschluss, Zubehör, Ausführung und Projektstand."""
from __future__ import annotations

import re
from datetime import date
from html import escape
from pathlib import Path

from PySide6.QtCore import QSize, Qt, QTimer
from PySide6.QtGui import QIcon, QImage, QImageReader, QPainter, QPalette, QPixmap
from PySide6.QtWidgets import (QCheckBox, QDialog, QDialogButtonBox, QFileDialog, QHBoxLayout, QInputDialog, QLineEdit, QListWidget,
                               QListWidgetItem, QMenu, QMessageBox, QScrollArea, QSizePolicy, QTableWidget, QTableWidgetItem, QToolButton, QVBoxLayout, QWidget)

from .. import alarm, calc, catalog, hardware, importer, notes, power, products, racks, signs
from ..calc import _num, days_text
from ..docs.engine import Book
from ..docs.forms import LAENDER
from ..model import Device, Photo, Revision
from . import capacitydialog, datasheet, icons, powerdialog
from .devices import MakerDialog
from .widgets import Combo, Slot, button, cells, fixed_scroll, label

IMAGES = "Bilder (*.png *.jpg *.jpeg *.webp *.bmp *.tif *.tiff)"


def _names(i, ds) -> str:
    return ", ".join(sorted(d.name for d in ds))


def _pick(i, kinds) -> list[tuple[str, str]]:
    return [("", "Nicht zugeordnet")] + [(d.id, d.name + (f", {d.product}" if d.product else "")) for d in i.doc.project.devices() if d.type in kinds]


def _result(i, make, lines: int = 2):
    """Ergebnis auf festem Platz, rechnet mit jeder Änderung neu. make() liefert (Text, in Ordnung), das Wichtigste zuerst."""
    w = Slot(lines)

    def show():
        text, ok = make()
        w.setText(text)
        w.setObjectName("muted" if ok else "bad")
        w.style().polish(w)
    i._refresh.append(show)
    return w


# --- Kamera ---
def task(i, sel: list[Device]):
    d, st = sel[0], i.doc.project.settings
    lv = catalog.levels(st.norm)

    def hint():
        n = (not d.purpose.strip()) + (not d.area.strip()) + (d.goal is None)
        return f"{n} Angaben offen" if n else catalog.goal_level(st.norm, d.goal).name
    box = i._fold("Aufgabe", hint)
    f = i._form(sel)
    f.text("Bereich", "area", tip="Was überwacht wird, z. B. „Eingangstür außen“")
    f.text("Zweck", "purpose", tip="Je Kamera nötig, z. B. „Schutz vor Einbruch“")
    f.text("Anlass", "interest", tip="Belegt das berechtigte Interesse, z. B. „zwei Einbrüche 2025“")
    f.choice("Zielstufe", "goal", [(None, "Bitte wählen")] + [(v.px_m, f"{v.name}, {_num(v.px_m)} px/m") for v in lv]
             + ([(d.goal, f"{_num(d.goal)} px/m")] if d.goal is not None and d.goal not in [v.px_m for v in lv] else []))
    f.number("Abstand zum Ziel", "goal_dist", 0, 1000, 1, 1, "m", empty=None, tip="Entfernung, in der die Zielstufe erreicht sein muss. Das Ziel steht auf dem Boden des Geschosses, jenseits der gezeichneten Fläche auf dem Gelände").setSpecialValueText("offen")
    box.addLayout(f)

    def check():
        if d.goal is None or not d.goal_dist:
            return "", True
        px = calc.density_at(i.doc.sheet, d, d.goal_dist, st.target_h)
        ok = px >= d.goal * 0.999
        return f"Erreicht {px:.0f} px/m in {_num(d.goal_dist)} m" + ("." if ok else f", gefordert sind {_num(d.goal)}."), ok
    box.addWidget(_result(i, check))


def recording(i, box: QVBoxLayout, sel: list[Device]) -> QWidget:
    """Ergänzt den Abschnitt „Aufzeichnung“ und liefert das Feld für den Ton."""
    d, p = sel[0], i.doc.project
    f = i._form(sel)
    f.choice("Betrieb", "rec_mode", list(catalog.REC_MODES.items()))
    days = f.number("Speicherdauer", "retention_days", 0, 365, 1, 1, "Tage", empty="wie Projekt")
    f.text("Begründung", "retention_reason", tip=f"Nötig über {days_text(signs.limit_days(p))}")
    sound = f.check("Tonaufnahme", "audio", tip="In aller Regel unzulässig (§ 201 StGB)")
    box.addLayout(f)
    i._refresh.append(lambda: days.setSpecialValueText(f"Projekt, {days_text(p.settings.retention_days)}"))
    box.addWidget(_result(i, lambda: (f"Über {days_text(signs.limit_days(p))} braucht eine Begründung.", False) if calc.retention(p, d) > signs.limit_days(p) and not d.retention_reason.strip()
                          else ("Tonaufnahme ist in aller Regel unzulässig.", False) if d.audio else (f"Bedarf {_num(calc.storage_tb(p, d), 2)} TB", True)))
    return sound


class _Values:
    """Macht Angaben der Dokumente für ein Formular zugänglich. Lesen ändert das Projekt nicht."""

    def __init__(self, project):
        object.__setattr__(self, "project", project)

    def __getattr__(self, key):
        return {"schild.nutzung": signs.use, "ds.land": signs.land, "schild.wer": signs.who, "plan.notizen": notes.mode}[key](self.project)

    def __setattr__(self, key, value):
        Book(self.project).values[key] = value


def sign(i):
    """Pflicht und Zuständigkeit für das Hinweisschild, gilt für das ganze Projekt."""
    p = i.doc.project
    box = i._fold("Hinweisschild", lambda: {None: "Pflicht offen", True: "Pflicht", False: "freiwillig"}[signs.duty(p)] + f", {signs.who(p)}")
    f = i._form([_Values(p)])
    pick = lambda options: [("", "Bitte wählen")] + [(o, o) for o in options]
    f.choice("Nutzung", "schild.nutzung", pick(signs.NUTZUNG), tip="Entscheidet, ob ein Schild vorgeschrieben ist")
    f.choice("Bundesland", "ds.land", pick(LAENDER), tip="Bestimmt Aufsichtsbehörde und übliche Speicherdauer")
    f.choice("Übernimmt", "schild.wer", [(o, o) for o in signs.WER], tip="Betreiber: Der Errichter übergibt ihm die Aufgabe im Übergabeprotokoll")
    box.addLayout(f)
    box.addWidget(_result(i, lambda: ("Nutzung wählen, dann steht hier, ob ein Schild vorgeschrieben ist.", True) if signs.duty(p) is None
                          else ("Ein Schild ist vorgeschrieben.", False) if signs.duty(p) and signs.who(p) == signs.WER[2]
                          else (("Vorgeschrieben. " if signs.duty(p) else "Nicht vorgeschrieben. ") + signs.reason(p), True), 4))


def note(i, sel):
    """Notiz am Gerät. Ihre Nummer steht am Symbol."""
    d, p = sel[0], i.doc.project
    text = lambda: d.note.strip().replace("\n", " ")
    box = i._fold("Notiz", lambda: (f"Nr. {notes.numbers(p).get(d.id, '')}" if text() else "keine"), True)
    f = i._form(sel)
    f.long_text("Inhalt", "note")
    box.addLayout(f)
    note_output(i, box)


def note_output(i, box):
    f = i._form([_Values(i.doc.project)])
    w = f.choice("Ausgabe", "plan.notizen", [(m, m) for m in notes.MODES], tip="Gilt für alle Notizen des Projekts, in Plänen und Dokumenten")
    box.addLayout(f)
    return w


def notes_fold(i):
    p = i.doc.project

    def count():
        n = len(notes.items(p))
        return "keine" if not n else "1 Notiz" if n == 1 else f"{n} Notizen"
    box = i._fold("Notizen", count)
    note_output(i, box)
    lst = label("", wrap=True)
    lst.setAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignTop)
    part = QWidget()
    part.setObjectName("side")
    lay = QVBoxLayout(part)
    lay.setContentsMargins(0, 0, 0, 0)
    lay.addWidget(lst)
    area = QScrollArea()  # feste Höhe, mehr Notizen rollen
    area.setWidgetResizable(True)
    area.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
    fixed_scroll(area)
    area.setFixedHeight(6 * 20)
    area.setWidget(part)
    box.addWidget(area)

    def show():
        got = notes.items(p)
        lst.setText("\n".join(f"{x.nr}  {x.ref}: {' '.join(x.text.split())[:80]}" for x in got[:30]) + (f"\nund {len(got) - 30} weitere" if len(got) > 30 else "")
                    or "Notiz an einer Kamera: Kamera auswählen, Abschnitt „Notiz“. Frei im Plan: Werkzeug „Notiz“.")
    i._refresh.append(show)


def lpr(i, sel):
    d = sel[0]
    box = i._fold("Kfz-Kennzeichen", lambda: "aus" if not d.lpr else f"{calc.plate(i.doc.sheet, d).px:.0f} px in {_num(d.lpr_dist)} m")
    f = i._form(sel)
    f.check("Kennzeichen erfassen", "lpr")
    f.number("Entfernung", "lpr_dist", 1, 200, 1, 1, "m", tip="Von der Kamera bis zum Kennzeichen, 0,50 m über der Fahrbahn")
    f.number("Seitlicher Winkel", "lpr_angle", 0, 89, 5, 0, "°", tip="Zwischen Blickrichtung und Fahrtrichtung")
    f.number("Geschwindigkeit", "lpr_speed", 1, 250, 5, 0, "km/h")
    f.choice("Bauart", "lpr_rows", [(1, "Einzeilig, 52 cm"), (2, "Zweizeilig, z. B. Motorrad")])
    box.addLayout(f)

    def check():
        if not d.lpr:
            return "Erfassung ist aus.", True
        x = calc.plate(i.doc.sheet, d)
        t = ("" if x.px < x.need else f"{x.px:.0f} px breit, nötig {x.need}. ") + f"Winkel {x.angle:.0f}°. Belichtung höchstens 1/{1 / x.shutter:.0f} s."
        return "\n".join([*x.problems, t]), not x.problems
    box.addWidget(_result(i, check, 4))


def connection(i, sel, camera: bool):
    d, p = sel[0], i.doc.project
    if d.type in ("rack", "patch", "lamp", "sign"):
        return
    names = {x.id: x.name for x in p.devices()}

    def hint():
        got = [names.get(x, "") for x in (d.switch, d.recorder, d.ups) if x]
        return ", ".join(got) if got else "offen"
    box = i._fold("Anschluss", hint)
    f = i._form(sel)
    if d.type not in ("switch", "ups"):
        f.choice("Switch", "switch", [o for o in _pick(i, ("switch", "nvr")) if o[0] != d.id])
        if len(sel) == 1:
            f.integer("Anschluss Nr.", "port", 0, 96).setSpecialValueText("offen")
    elif d.type == "switch":
        f.choice("Verbunden mit", "switch", [o for o in _pick(i, ("switch", "nvr")) if o[0] != d.id], tip="Übergeordneter Switch")
    if camera:
        f.choice("Rekorder", "recorder", _pick(i, ("nvr",)))
    if d.type != "ups" and (not camera or d.mains_w):
        f.choice("USV", "ups", _pick(i, ("ups",)))
    box.addLayout(f)

    def problems():
        if d.switch and d.port and any(x.switch == d.switch and x.port == d.port and x.id != d.id for x in p.devices()):
            return f"Anschluss {d.port} ist doppelt belegt.", False
        return "", True
    box.addWidget(_result(i, problems, 1))


def site(i, sel):
    d = sel[0]
    box = i._fold("Montageort", lambda: d.mount.replace("\n", " ") or "offen")
    f = i._form(sel)
    f.text("Ort, Untergrund", "mount", tip="z. B. „Fassade, Vollwärmeschutz“")
    f.text("Licht vor Ort", "light", tip="z. B. „Straßenlaterne, nachts 10 Lux“")
    box.addLayout(f)
    box.addWidget(_result(i, lambda: (calc.sun_hint(d, i.doc.sheet) if i.doc.sheet else "", True)))


def accessories(i, sel):
    d = sel[0]
    box = i._fold("Zubehör", lambda: "1 Teil" if len(d.accessories) == 1 else f"{len(d.accessories)} Teile" if d.accessories else "keins")
    lst = Slot(3, "")
    box.addWidget(lst)
    i._refresh.append(lambda: lst.setText("\n".join(d.accessory_texts()) or "Kein Zubehör gewählt."))

    def choose():
        dlg = AccessoryDialog(i, d)
        if dlg.exec():
            names, new, old = dlg.chosen(), dlg.notes(), dict(d.accessory_notes)
            for x in sel:
                x.accessories = list(names)
                # Unveränderte Bemerkungen überschreiben bei mehreren Geräten nicht die der anderen
                texts = {a: new.get(a, "") if new.get(a, "") != old.get(a, "") else x.accessory_notes.get(a, "") for a in names}
                x.accessory_notes = {a: t for a, t in texts.items() if t}
            i.doc.touch()
            i.doc.commit()
    box.addWidget(button("Zubehör wählen …", choose))


class AccessoryDialog(QDialog):
    """Passendes Axis-Zubehör, dazu eigene Einträge. Bemerkungen stehen neben dem Teil."""
    HINT = "Anklicken und schreiben, z. B. „RAL 7016“ oder „liegt beim Kunden“"

    def __init__(self, parent, d: Device):
        super().__init__(parent)
        self.setWindowTitle(f"Zubehör für {d.product or d.name}")
        self.resize(760, 620)
        box = QVBoxLayout(self)
        box.setContentsMargins(16, 16, 16, 16)
        box.setSpacing(8)
        self.search = QLineEdit(placeholderText="Suchen, z. B. Wandhalter, Mast, T91", clearButtonEnabled=True)
        self.search.setAccessibleName("Zubehör suchen")
        self.search.textChanged.connect(self._find)
        box.addWidget(self.search)
        self.list = QTableWidget(0, 2)
        self.list.setAccessibleName("Zubehör mit Bemerkungen")
        self.list.setHorizontalHeaderLabels(["Zubehör", "Bemerkung"])
        self.list.verticalHeader().hide()
        self.list.verticalHeader().setDefaultSectionSize(30)
        self.list.setShowGrid(False)
        self.list.setSelectionMode(QTableWidget.SelectionMode.SingleSelection)
        self.list.setEditTriggers(QTableWidget.EditTrigger.AllEditTriggers)
        self.list.horizontalHeader().setStretchLastSection(True)
        self.list.horizontalHeader().setDefaultAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)
        self.list.setColumnWidth(0, 440)
        self.list.itemChanged.connect(self._noted)
        box.addWidget(self.list, 1)
        items = hardware.accessories(d.product.removeprefix("Axis ")) if products.find(d.product) else []
        known = {a.name for a in items}
        for name in d.accessories:
            if name not in known:
                self._add(name, name, True, d.accessory_notes.get(name, ""))
        for a in items:
            fit = {"dabei": "liegt bei", "empfohlen": "empfohlen"}.get(a.fit, "")
            more = "braucht weiteres Zubehör" if a.needs_more else ""
            self._add(a.name, f"{a.name}, " + ", ".join(t for t in (a.kind, fit, more) if t), a.name in d.accessories, d.accessory_notes.get(a.name, ""))
        if not items:
            box.addWidget(label("Für dieses Modell liegt keine Zubehörliste vor. Eigene Teile lassen sich eintragen.", "muted", True))
        row = QHBoxLayout()
        self.own = QLineEdit(placeholderText="Eigenes Teil")
        self.own.setAccessibleName("Eigenes Teil")
        self.own.returnPressed.connect(self._own)
        row.addWidget(self.own, 1)
        b = button("Hinzufügen", self._own)
        b.setAutoDefault(False)
        row.addWidget(b)
        box.addLayout(row)
        bb = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        ok = bb.button(QDialogButtonBox.StandardButton.Ok)
        ok.setText("Übernehmen")
        ok.setProperty("primary", True)
        ok.setAutoDefault(False)
        bb.button(QDialogButtonBox.StandardButton.Cancel).setText("Abbrechen")
        bb.button(QDialogButtonBox.StandardButton.Cancel).setAutoDefault(False)
        bb.accepted.connect(self.accept), bb.rejected.connect(self.reject)
        box.addWidget(bb)

    def _add(self, name, text, on, note=""):
        it = QTableWidgetItem(text)
        it.setData(Qt.ItemDataRole.UserRole, name)
        it.setToolTip(text)
        it.setFlags(Qt.ItemFlag.ItemIsEnabled | Qt.ItemFlag.ItemIsSelectable | Qt.ItemFlag.ItemIsUserCheckable)
        it.setCheckState(Qt.CheckState.Checked if on else Qt.CheckState.Unchecked)
        remark = QTableWidgetItem(note)
        remark.setToolTip(note or self.HINT)
        n = self.list.rowCount()
        self.list.insertRow(n)
        self.list.setItem(n, 0, it)
        self.list.setItem(n, 1, remark)
        return it

    def _noted(self, it):
        """Wer eine Bemerkung schreibt, will das Teil."""
        if it.column() != 1:
            return
        it.setToolTip(it.text() or self.HINT)
        if it.text().strip():
            self.list.item(it.row(), 0).setCheckState(Qt.CheckState.Checked)

    def _own(self):
        if t := self.own.text().strip():
            self.search.clear()
            self.list.scrollToItem(self._add(t, t, True))
            self.own.clear()

    def _find(self, t):
        words = t.lower().split()
        for n in range(self.list.rowCount()):
            text = f"{self.list.item(n, 0).text()} {self.list.item(n, 1).text()}".lower()
            self.list.setRowHidden(n, not all(w in text for w in words))

    def accept(self):
        self.list.setCurrentCell(-1, -1)  # offene Eingabe übernehmen
        super().accept()

    def _checked(self) -> list[tuple[str, str]]:
        rows = [(self.list.item(n, 0), self.list.item(n, 1).text().strip()) for n in range(self.list.rowCount())]
        return [(it.data(Qt.ItemDataRole.UserRole), note) for it, note in rows if it.checkState() == Qt.CheckState.Checked]

    def chosen(self) -> list[str]:
        return list(dict.fromkeys(name for name, _ in self._checked()))

    def notes(self) -> dict[str, str]:
        return {name: note for name, note in self._checked() if note}


def identity(i, sel):
    d = sel[0]
    if len(sel) > 1:
        return
    box = i._fold("Ausführung", lambda: d.ip or ("SN " + d.serial if d.serial else "offen"))
    f = i._form(sel)
    f.text("Seriennummer", "serial")
    f.text("IP-Adresse", "ip")
    f.text("MAC-Adresse", "mac")
    f.text("Firmware", "firmware")
    box.addLayout(f)
    box.addWidget(label("Keine Kennwörter eintragen. Die Projektdatei ist nicht verschlüsselt.", "muted", True))


# --- Fotos ---
def read_photo(path: str) -> tuple[bytes, str] | None:
    r = QImageReader(path)
    r.setAutoTransform(True)
    img = r.read()
    if img.isNull():
        return None
    if max(img.width(), img.height()) > 2000:
        img = img.scaled(2000, 2000, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation)
    return importer.jpeg(img), "jpg"


class _Photos(QListWidget):
    def paintEvent(self, e):
        super().paintEvent(e)
        if not self.count():
            p = QPainter(self.viewport())
            p.setPen(self.palette().color(QPalette.ColorRole.PlaceholderText))
            p.drawText(self.viewport().rect(), Qt.AlignmentFlag.AlignCenter, "Noch keine Fotos")


def photos(i, d: Device | None):
    """Bilder zu einem Gerät, ohne Gerät zur Begehung."""
    p = i.doc.project
    own = lambda: [f for f in p.photos if f.device == (d.id if d else "")]
    box = i._fold("Fotos" if d else "Fotos der Begehung", lambda: str(len(own())) if own() else "keine")
    lst = _Photos()
    lst.setObjectName("photos")
    lst.setIconSize(QSize(96, 64))
    lst.setAccessibleName("Fotos")
    lst.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
    lst.setTextElideMode(Qt.TextElideMode.ElideRight)
    lst.setFixedHeight(2 * 70 + 4)
    fixed_scroll(lst)
    kinds = catalog.PHOTO_KINDS if d else {"ort": "Foto"}

    def fill():
        ph = own()
        if [f.id for f in ph] == [lst.item(n).data(Qt.ItemDataRole.UserRole) for n in range(lst.count())]:
            return
        lst.clear()
        for f in ph:
            it = QListWidgetItem(QIcon(QPixmap.fromImage(QImage.fromData(f.image or b"").scaled(192, 128, Qt.AspectRatioMode.KeepAspectRatio))),
                                 f.caption or kinds.get(f.kind, ""))
            it.setData(Qt.ItemDataRole.UserRole, f.id)
            it.setToolTip(it.text())
            it.setSizeHint(QSize(0, 70))
            lst.addItem(it)
    i._refresh.append(fill)
    box.addWidget(lst)

    def add(kind):
        files, _ = QFileDialog.getOpenFileNames(i, "Fotos hinzufügen", "", IMAGES)
        for path in files:
            got = read_photo(path)
            if got is None:
                QMessageBox.warning(i, "Fotos", f"„{Path(path).name}“ lässt sich nicht lesen.")
                continue
            i.doc.add_photo(Photo(device=d.id if d else "", kind=kind, caption="" if d else Path(path).stem, image=got[0], image_ext=got[1]))

    def current():
        it = lst.currentItem()
        return next((f for f in p.photos if it and f.id == it.data(Qt.ItemDataRole.UserRole)), None)

    def rename():
        if f := current():
            t, ok = QInputDialog.getText(i, "Beschriftung", "Text unter dem Foto:", text=f.caption)
            if ok:
                f.caption = t.strip()
                lst.currentItem().setText(f.caption or kinds.get(f.kind, ""))
                i.doc.touch()

    def drop():
        if f := current():
            p.photos.remove(f)
            i.doc.touch()
            i.doc.commit()
    b = QToolButton()
    b.setText("Hinzufügen")
    b.setProperty("box", True)
    m = QMenu(b)
    for k, t in kinds.items():
        m.addAction(t + " …", lambda k=k: add(k))
    b.setMenu(m)
    b.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup)
    name, out = button("Beschriften …", rename), button("Entfernen", drop)
    box.addWidget(b)
    b.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Fixed)
    box.addLayout(cells(name, out))
    i._refresh.append(lambda: [x.setEnabled(bool(own())) for x in (name, out)])
    lst.itemDoubleClicked.connect(lambda _: rename())


# --- Netzwerkschrank ---
def _later(fn):
    """Erst nach dem Klick: Der Wechsel baut die Seite mit dem geklickten Feld neu auf."""
    QTimer.singleShot(0, fn)


def rack(i, d: Device):
    """Inhalt eines Schranks. Eingebaute Geräte stehen nicht einzeln im Plan."""
    p, s = i.doc.project, i.doc.sheet
    i._section("Eingebaute Geräte")
    lst = QListWidget()
    lst.setAccessibleName("Eingebaute Geräte")
    lst.setIconSize(QSize(20, 20))
    lst.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
    lst.setTextElideMode(Qt.TextElideMode.ElideRight)
    fixed_scroll(lst)
    lst.setFixedHeight(5 * 28 + 4)
    lst.setToolTip("Anklicken öffnet die Eigenschaften des Geräts")
    pick = lambda it: _later(lambda id_=it.data(Qt.ItemDataRole.UserRole): i.doc.select([id_]))
    lst.itemClicked.connect(pick)
    lst.itemActivated.connect(pick)
    i.box.addWidget(lst)
    total = Slot(2)
    i.box.addWidget(total)

    def show():
        got = sorted(racks.contents(s, d), key=lambda x: (racks.FITS.index(x.type) if racks.fits(x) else 99, x.name))
        rows = [(x.id, x.type, f"{x.name}, {x.product or catalog.get(x.type).label}") for x in got]
        if rows != [(lst.item(n).data(Qt.ItemDataRole.UserRole), lst.item(n).data(Qt.ItemDataRole.UserRole + 1), lst.item(n).text()) for n in range(lst.count())]:
            lst.clear()
            for id_, key, text in rows:
                it = QListWidgetItem(icons.device_icon(key), text)
                it.setData(Qt.ItemDataRole.UserRole, id_)
                it.setData(Qt.ItemDataRole.UserRole + 1, key)
                it.setToolTip(text)
                it.setSizeHint(QSize(0, 28))
                lst.addItem(it)
        total.setText(f"{len(got)} {'Gerät' if len(got) == 1 else 'Geräte'}, {_num(sum(x.mains_w for x in got))} W am Netz ohne PoE-Verbraucher" if got else
                      "Noch leer. Geräte hier einbauen oder im Plan auf den Schrank ziehen.")
    i._refresh.append(show)
    b = QToolButton()
    b.setText("Einbauen")
    b.setProperty("box", True)
    b.setMenu(rack_menu(i, d, QMenu(b)))
    b.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup)
    b.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Fixed)
    move = button("Aus dem Plan …", lambda: adopt(i, d))
    move.setToolTip("Einzeln gesetzte Geräte in diesen Schrank übernehmen")
    i._refresh.append(lambda: move.setEnabled(any(racks.fits(x) and x.rack != d.id for x in s.devices)))
    i.box.addLayout(cells(b, move))
    accessories(i, [d])


def rack_menu(i, d: Device, m: QMenu) -> QMenu:
    def new(key):
        racks.add(i.doc.project, i.doc.sheet, d, key)
        i.doc.touch()
        i.doc.commit()
    for key in racks.FITS:
        m.addAction(icons.device_icon(key), catalog.get(key).label, lambda key=key: new(key))
    return m


def adopt(i, d: Device):
    """Dialog: Geräte dieses Plans ankreuzen, die in den Schrank gehören."""
    s = i.doc.sheet
    ds = [x for x in s.devices if racks.fits(x) and x.rack != d.id]
    names = {x.id: x.name for x in racks.all_racks(s)}
    dlg = QDialog(i)
    dlg.setWindowTitle(f"In {d.name or 'den Schrank'} einbauen")
    dlg.resize(420, 420)
    box = QVBoxLayout(dlg)
    lst = QListWidget()
    lst.setAccessibleName("Geräte im Plan")
    for x in ds:
        it = QListWidgetItem(icons.device_icon(x.type), f"{x.name}, {x.product or catalog.get(x.type).label}" + (f" (jetzt {names[x.rack]})" if x.rack in names else ""))
        it.setData(Qt.ItemDataRole.UserRole, x.id)
        it.setFlags(Qt.ItemFlag.ItemIsEnabled | Qt.ItemFlag.ItemIsUserCheckable)
        it.setCheckState(Qt.CheckState.Unchecked)
        lst.addItem(it)
    box.addWidget(lst)
    bb = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
    bb.button(QDialogButtonBox.StandardButton.Ok).setText("Einbauen")
    bb.button(QDialogButtonBox.StandardButton.Cancel).setText("Abbrechen")
    bb.accepted.connect(dlg.accept), bb.rejected.connect(dlg.reject)
    box.addWidget(bb)
    if dlg.exec():
        on = {lst.item(n).data(Qt.ItemDataRole.UserRole) for n in range(lst.count()) if lst.item(n).checkState() == Qt.CheckState.Checked}
        if on:
            i.doc.put_in_rack([x for x in ds if x.id in on], d)


def rack_choice(i, f, sel: list[Device]):
    """Zeile „Schrank“: einbauen, umziehen oder wieder einzeln in den Plan stellen."""
    s = i.doc.sheet
    found = {r.id: r for r in racks.all_racks(s)}
    w = Combo()
    w.addItem("Einzeln im Plan", "")
    for r in found.values():
        w.addItem(r.name or "Netzwerkschrank", r.id)
    w.setCurrentIndex(w.findData(sel[0].rack))
    w.setAccessibleName("Schrank")
    w.setEnabled(bool(found))
    w.setToolTip("Eingebaut steht das Gerät nicht mehr einzeln im Plan" if found else "Zuerst einen Netzwerkschrank in den Plan setzen")
    w.activated.connect(lambda _: _later(lambda id_=w.currentData(): i.doc.put_in_rack(sel, found[id_]) if id_ else i.doc.take_out(sel)))
    f.row("Schrank", w)
    go = button("Schrank öffnen", lambda: _later(lambda: i.doc.select([sel[0].rack])))
    go.setEnabled(bool(sel[0].rack))
    i.box.addWidget(go)


# --- Rekorder, Switch, USV ---
def model_box(i, sel):
    """Brand und Einbruch: Modell aus den Katalogen wählen, darunter die Bestellangaben."""
    d = sel[0]
    if not alarm.models(d.type) or any(e.type != d.type for e in sel):
        return

    def pick():
        dlg = MakerDialog(i.window(), d.type, d.product)
        if dlg.exec() and dlg.product():
            for e in sel:
                alarm.apply(dlg.product(), e)
            i.doc.touch()
            i.doc.commit()
            i.rebuild()
        dlg.deleteLater()
    known = alarm.find(d.product)
    sheet_btn = button("Datenblatt", lambda: datasheet.show(i.window(), known, i.doc.project.settings.norm))
    sheet_btn.setEnabled(known is not None)
    i.box.addLayout(cells(button("Modell wechseln …" if known else "Modell wählen …", lambda: _later(pick)), sheet_btn))

    def info():
        x = alarm.find(d.product)
        return "\n".join(t for t in (x.text, x.facts) if t) if x else "Noch kein Modell aus dem Katalog gewählt."
    i.box.addWidget(_result(i, lambda: (info(), True), 3))


def power_box(i, sel):
    """Brand, Einbruch und Zutritt: Strom laut Hersteller oder eigener Wert, darunter das Ergebnis des Strangs."""
    d, p = sel[0], i.doc.project
    if any(catalog.get(e.type).group not in ("fire", "intrusion", "access") or (e.type in power.SOURCES) != (d.type in power.SOURCES) for e in sel):
        return
    source = d.type in power.SOURCES
    data = power.supply(d) if source else None

    def hint():
        if source:
            f = power.analyse(p).feed(d.id)
            return "offen" if f is None or f.fed_by else f"{_num(f.need_ah)} Ah nötig"
        x = power.analyse(p).draws.get(d.id) or power.draw(d)
        return "kein Eigenverbrauch" if x.rest == 0 == x.alarm else power.ma(x.rest if x.rest else x.alarm)
    box = i._fold("Strom und Leitung", hint)
    f = i._form(sel)
    own = "laut Hersteller" if alarm.find(d.product) else "offen"
    tip = "Leer gelassen gilt der Wert des Herstellers"
    if not source:
        keys = [x.system for x in power.draws(d.product)] or [k for k in power.systems() if k not in ("poe", "ohne")]
        if d.bus and d.bus not in keys:
            keys.append(d.bus)
        f.choice("System", "bus", [("", "Nach der Zentrale")] + [(k, power.systems()[k].name) for k in keys])
    f.number("Eigenverbrauch" if source else "Strom in Ruhe", "i_rest", -1, 100000, 1, 3, "mA", tip=tip, empty=own)
    f.number("Eigen im Alarm" if source else "Strom im Alarm", "i_alarm", -1, 100000, 1, 3, "mA", tip=tip, empty=own)
    if source:
        f.number("Strom extern", "psu_ma", -1, 100000, 100, 0, "mA", tip="Dauernd für angeschlossene Geräte verfügbar. " + tip, empty=own)
        f.number("Akku", "battery_ah", -1, 1000, 1, 1, "Ah", tip="Eingebaute Kapazität bei der Spannung der Zentrale", empty="größter möglicher" if data.ah else "offen")
    box.addLayout(f)

    def result():
        x = power.analyse(p)
        if source:
            y = x.feed(d.id)
            if not (y.circuits or y.children):
                return "Noch keine Geräte mit Kabel verbunden.", True
            row = power.feed_row(y)
            return "\n".join([*y.problems, *y.hints, f"Ruhe {row[1]}, Alarm {row[2]}", f"{row[3]}: " + (f"Akku {row[4]}, geplant {row[5]}" if row[4] else f"versorgt {row[5]}"),
                              *([f"Offen: {', '.join(y.open)}"] if y.open else [])]), not y.problems
        y = x.draws.get(d.id) or power.draw(d)
        name = power.systems()[y.system].name if y.system else "System offen, Modell wählen"
        lines = [t for t, k in x.clashes if k == d.id]
        bad = bool(lines)
        for c in x.of(d.id):
            bad = bad or bool(c.problems)
            r = power.circuit_row(c)
            lines += [*c.problems, f"{c.name}: {r[1]} Geräte, {r[2]}, {r[5]}"]
        lines.append(f"{name}: Ruhe {power.ma(y.rest)}, Alarm {power.ma(y.alarm)}")
        return "\n".join(lines), not bad
    box.addWidget(_result(i, result, 5))
    box.addWidget(button("Alle Stränge zeigen …", lambda: _later(lambda: powerdialog.show(i.window(), i.doc))))


def hardware_box(i, sel):
    d, p = sel[0], i.doc.project
    if d.type in ("nvr", "switch"):
        b = QToolButton()
        b.setText("Axis-Modell wählen")
        b.setProperty("box", True)
        m = QMenu(b)
        for h in hardware.all_hardware():
            if h.kind == d.type:
                m.addAction(h.name, lambda h=h: ([hardware.apply(h, x) for x in sel], i.doc.touch(), i.doc.commit(), i.rebuild()))
        b.setMenu(m)
        b.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup)
        b.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Fixed)
        i.box.addWidget(b)
    if d.type == "nvr":
        i._section("Rekorder")
        f = i._form(sel)
        f.integer("Kanäle", "channels", 0, 1024)
        f.integer("Festplatten", "disks", 0, 64)
        f.number("Größe je Platte", "disk_tb", 0, 100, 2, 1, "TB")
        h = hardware.find(d.product)
        f.choice("RAID", "raid", [(r, "Ohne" if r == "ohne" else r) for r in catalog.RAID if not h or not h.raid_options or r in h.raid_options or r == d.raid])
        f.number("Höchste Datenrate", "max_mbit", 0, 10000, 10, 0, "Mbit/s").setSpecialValueText("offen")
        i.box.addLayout(f)

        def load():
            x = calc.recorder_load(p, d)
            if not x.members:
                return "Noch keine Kamera zugeordnet. Kameras markieren und unter „Anschluss“ den Rekorder wählen.", True
            t = f"{_num(x.need_tb, 2)} TB nötig, {_num(x.usable_tb, 1)} TB nutzbar, {_num(x.mbit)} Mbit/s\n{_names(i, x.members)}"
            return "\n".join([*x.problems, t]), not x.problems
        i.box.addWidget(_result(i, load, 4))
        assign(i, d, "recorder", lambda x: catalog.is_camera(x))
        i.box.addWidget(button("Mit Kameras abgleichen …", lambda: _later(lambda: capacitydialog.show(i.window(), i.doc, d.id))))
    if d.type in ("switch", "nvr"):
        i._section("Anschlüsse")
        f = i._form(sel)
        f.integer("PoE-Anschlüsse", "ports", 0, 256)
        f.number("PoE-Budget", "poe_budget", 0, 3000, 10, 0, "W")
        i.box.addLayout(f)

        def ports():
            x = calc.switch_load(p, d)
            if not x.members:
                return ("Noch kein Gerät angeschlossen." if d.type == "switch" else ""), True
            t = f"{_num(x.poe_w)} W von {_num(d.poe_budget)} W" + (f", {len(x.members)} von {d.ports} Anschlüssen" if d.ports else "")
            return "\n".join([*x.problems, t, _names(i, x.members)]), not x.problems
        i.box.addWidget(_result(i, ports, 4))
        assign(i, d, "switch", lambda x: x.poe_w > 0 and x.type not in ("switch", "nvr", "ups"))
    if d.type == "ups":
        i._section("Notstrom")
        f = i._form(sel)
        f.number("Kapazität", "ups_wh", 0, 100000, 50, 0, "Wh")
        f.number("Geforderte Laufzeit", "ups_min", 0, 1440, 5, 0, "min").setSpecialValueText("offen")
        i.box.addLayout(f)

        def run():
            m = calc.ups_minutes(p, d)
            if not m:
                return "Noch kein Gerät mit Verbrauch zugeordnet.", True
            ok = not d.ups_min or m >= d.ups_min
            return f"{_num(calc.ups_load_w(p, d))} W Last, hält etwa {m:.0f} min" + ("" if ok else f", gefordert sind {d.ups_min:.0f} min"), ok
        i.box.addWidget(_result(i, run))
        assign(i, d, "ups", lambda x: x.type in ("switch", "nvr", "monitor", "ap") or x.mains_w > 0)


def assign(i, hub: Device, attr: str, fits):
    """Alle passenden Geräte des Projekts ankreuzen."""
    def choose():
        ds = [x for x in i.doc.project.devices() if x.id != hub.id and fits(x)]
        names = {x.id: x.name for x in i.doc.project.devices()}
        dlg = QDialog(i)
        dlg.setWindowTitle(f"{hub.name} zuordnen")
        dlg.resize(420, 480)
        box = QVBoxLayout(dlg)
        lst = QListWidget()
        for x in ds:
            now = getattr(x, attr)
            it = QListWidgetItem(x.name + (f", {x.product}" if x.product else "") + (f" (jetzt {names[now]})" if now and now != hub.id and now in names else ""))
            it.setData(Qt.ItemDataRole.UserRole, x.id)
            it.setFlags(Qt.ItemFlag.ItemIsEnabled | Qt.ItemFlag.ItemIsUserCheckable)
            it.setCheckState(Qt.CheckState.Checked if now == hub.id else Qt.CheckState.Unchecked)
            lst.addItem(it)
        box.addWidget(lst)
        every = QCheckBox("Alle")
        every.toggled.connect(lambda on: [lst.item(n).setCheckState(Qt.CheckState.Checked if on else Qt.CheckState.Unchecked) for n in range(lst.count())])
        box.addWidget(every)
        bb = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        bb.button(QDialogButtonBox.StandardButton.Ok).setText("Zuordnen")
        bb.button(QDialogButtonBox.StandardButton.Cancel).setText("Abbrechen")
        bb.accepted.connect(dlg.accept), bb.rejected.connect(dlg.reject)
        box.addWidget(bb)
        if dlg.exec():
            on = {lst.item(n).data(Qt.ItemDataRole.UserRole) for n in range(lst.count()) if lst.item(n).checkState() == Qt.CheckState.Checked}
            set_members(ds, hub, attr, on)
            i.doc.touch()
            i.doc.commit()
    i.box.addWidget(button("Kameras zuordnen …" if attr == "recorder" else "Geräte zuordnen …", choose))


def set_members(ds, hub, attr, on: set[str]):
    for x in ds:
        if x.id in on and getattr(x, attr) != hub.id:
            setattr(x, attr, hub.id)
            if attr == "switch":
                x.port = 0
        elif x.id not in on and getattr(x, attr) == hub.id:
            setattr(x, attr, "")
            if attr == "switch":
                x.port = 0


# --- Projekt ---
def revisions(i):
    p = i.doc.project
    box = i._fold("Änderungsstand", lambda: f"Stand {p.revisions[-1].index}" if p.revisions else "noch keiner")
    lst = Slot(4, "")
    box.addWidget(lst)
    i._refresh.append(lambda: lst.setText("\n".join(f"{r.index}, {r.date}: {r.text}" for r in reversed(p.revisions)) or "Noch kein Stand festgehalten."))

    def add():
        nxt = next_index([r.index for r in p.revisions])
        t, ok = QInputDialog.getText(i, "Neuer Stand", f"Stand {nxt}. Was wurde geändert?", text="" if p.revisions else "Erste Ausgabe")
        if ok and t.strip():
            p.revisions.append(Revision(nxt, date.today().strftime("%d.%m.%Y"), t.strip(), p.author))
            i.doc.touch()
            i.doc.commit()

    def drop():
        if p.revisions:
            p.revisions.pop()
            i.doc.touch()
            i.doc.commit()
    b = button("Letzten entfernen", drop)
    i._refresh.append(lambda: b.setEnabled(bool(p.revisions)))
    box.addLayout(cells(button("Neuer Stand …", add), b))


def next_index(old: list[str]) -> str:
    """A bis Z, danach AA, AB …"""
    n = len(old) + 1
    s = ""
    while n:
        n, r = divmod(n - 1, 26)
        s = chr(65 + r) + s
    return s


def next_variant(p) -> str:
    """Nach der höchsten vergebenen: Variante A, B, … Z, AA, AB."""
    def value(letters):
        n = 0
        for c in letters:
            n = n * 26 + ord(c) - 64
        return n
    used = [value(m[1]) for x in (p.variant, *(v.name for v in p.variants)) if (m := re.fullmatch(r"Variante ([A-Z]{1,2})", x.strip()))]
    n, out = max(used, default=1) + 1, ""  # der erste Stand gilt auch umbenannt als A
    while n:
        n, r = divmod(n - 1, 26)
        out = chr(65 + r) + out
    return f"Variante {out}"


def variants(i):
    p = i.doc.project
    box = i._fold("Varianten", lambda: p.variant if p.variants else "keine")
    f = i._form([p])
    f.text("Diese Variante", "variant")
    box.addLayout(f)
    copy = button("Kopie als neue Variante …", lambda: new())  # vor der Liste, damit der Knopf beim Wachsen stehen bleibt
    copy.setEnabled(bool(p.sheets))
    box.addWidget(copy)
    for v in p.variants:
        name = Slot(1, "", Qt.AlignmentFlag.AlignVCenter)
        name.setText(v.name)

        def drop(v=v):
            if QMessageBox.question(i, "Variante löschen", f"„{v.name}“ mit allen Plänen löschen?") == QMessageBox.StandardButton.Yes:
                p.variants.remove(v)
                i.doc.touch()
                i.doc.commit()
                i.rebuild()
        box.addLayout(cells(name, button("Öffnen", lambda v=v: i.doc.use_variant(v.id)), button("Löschen", drop)))

    def new():
        t, ok = QInputDialog.getText(i, "Neue Variante", "Der jetzige Stand bleibt erhalten. Name der Kopie:", text=next_variant(p))
        if ok and t.strip():
            i.doc.store_variant(t.strip())
            i.rebuild()


def prices(i):
    """Preise für Zubehör und Kabel. Gerätepreise stehen am Gerät."""
    p = i.doc.project
    box = i._fold("Preise für Material", lambda: f"{sum(1 for v in p.prices.values() if v)} eingetragen" if p.prices else "keine")

    def edit():
        items = [x for x in calc.bom(p)]
        own = {d.product or catalog.get(d.type).label for d in p.devices()}
        items = [x for x in items if x.name not in own]
        dlg = QDialog(i)
        dlg.setWindowTitle("Preise für Zubehör und Kabel")
        dlg.resize(560, 480)
        v = QVBoxLayout(dlg)
        t = QTableWidget(len(items), 3)
        t.setHorizontalHeaderLabels(["Artikel", "Menge", "Einzelpreis in €"])
        t.verticalHeader().hide()
        t.horizontalHeader().setStretchLastSection(True)
        t.setColumnWidth(0, 270)
        for r, x in enumerate(items):
            for c, s in enumerate((x.name, f"{x.qty:.0f} {x.unit}", _num(p.prices.get(x.name, 0) or 0, 2) if p.prices.get(x.name) else "")):
                it = QTableWidgetItem(s)
                if c < 2:
                    it.setFlags(Qt.ItemFlag.ItemIsEnabled)
                t.setItem(r, c, it)
        v.addWidget(t if items else label("Noch kein Zubehör und keine Kabel geplant.", "muted"))
        bb = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        bb.button(QDialogButtonBox.StandardButton.Ok).setText("Übernehmen")
        bb.button(QDialogButtonBox.StandardButton.Cancel).setText("Abbrechen")
        bb.accepted.connect(dlg.accept), bb.rejected.connect(dlg.reject)
        v.addWidget(bb)
        if dlg.exec():
            from ..docs.auto import parse
            t.setCurrentCell(-1, -1)
            for r, x in enumerate(items):
                p.prices[x.name] = parse(t.item(r, 2).text())
            p.prices = {k: x for k, x in p.prices.items() if x}
            i.doc.touch()
            i.doc.commit()
    box.addWidget(button("Preise bearbeiten …", edit))


def issues_html(p, colors: dict, items=None) -> str:
    """Offene Punkte für die Auswertung. Verweise führen zum Gerät. `items`: Ergebnis von `calc.check`, falls es schon vorliegt."""
    items = calc.check(p) if items is None else items
    if not items:
        return ""
    row = lambda x: (f"<a href='geraet:{x.device}' style='color:{colors['accent']}'>{escape(x.text)}</a>" if x.device else escape(x.text))
    out = []
    for title, must in (("Zu klären", True), ("Hinweise", False)):
        got = [x for x in items if x.must == must]
        if got:
            out.append(f"<h3>{title} ({len(got)})</h3>" + "".join(f"<p style='margin:3px 0'>{row(x)}</p>" for x in got[:40])
                       + (f"<p style='color:{colors['muted']}'>und {len(got) - 40} weitere, siehe Dokument „Planungsprüfung“</p>" if len(got) > 40 else ""))
    return "".join(out)
