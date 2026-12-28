"""Funktionssuche: findet jeden Menüpunkt nach Stichwort und führt ihn aus."""
from __future__ import annotations

from PySide6.QtCore import QEvent, Qt
from PySide6.QtGui import QAction, QKeySequence
from PySide6.QtWidgets import QDialog, QLineEdit, QListWidget, QListWidgetItem, QMenu, QVBoxLayout

ROLE = Qt.ItemDataRole.UserRole


def functions(menu, path: tuple[str, ...] = ()) -> list[tuple[QAction, tuple[str, ...]]]:
    """Alle Menüpunkte mit ihrem Weg, in der Reihenfolge der Menüs."""
    out = []
    for a in menu.actions():
        if a.isSeparator():
            continue
        sub = a.menu()
        out += functions(sub, (*path, a.text())) if isinstance(sub, QMenu) else [(a, path)]
    return out


class FunctionFinder(QDialog):
    def __init__(self, window):
        super().__init__(window)
        self.setWindowTitle("Funktion suchen")
        self.resize(560, 460)
        self.search = QLineEdit(placeholderText="Stichwort, z. B. Kunde, Maßstab oder Maustaste", clearButtonEnabled=True)
        self.search.setAccessibleName("Funktion suchen")
        self.list = QListWidget()
        self.list.setAccessibleName("Gefundene Funktionen")
        box = QVBoxLayout(self)
        box.setContentsMargins(16, 16, 16, 16)
        box.setSpacing(8)
        box.addWidget(self.search)
        box.addWidget(self.list, 1)
        self.found = functions(window.menuBar())
        self.search.textChanged.connect(self.find)
        self.search.returnPressed.connect(self.run)
        self.search.installEventFilter(self)
        self.list.itemActivated.connect(lambda _: self.run())
        self.list.itemClicked.connect(lambda _: self.run())
        self.find("")

    def find(self, text: str):
        """Jedes Wort muss vorkommen. Treffer im Namen stehen vor Treffern im Weg oder in den Stichwörtern."""
        words = text.casefold().split()
        hits = []
        for a, path in self.found:
            name = a.text().casefold()
            rest = f"{name} {' '.join(path)} {a.property('words') or ''}".casefold()
            if all(w in rest for w in words):
                hits.append((not all(w in name for w in words), a, path))
        self.list.clear()
        for _, a, path in sorted(hits, key=lambda h: h[0]):
            key = a.shortcut().toString(QKeySequence.SequenceFormat.NativeText)
            it = QListWidgetItem(" › ".join((*path, a.text())) + (f"   {key}" if key else ""))
            it.setData(ROLE, self.found.index((a, path)))
            if not a.isEnabled():
                it.setFlags(Qt.ItemFlag.NoItemFlags)
                it.setToolTip("Gerade nicht verfügbar")
            self.list.addItem(it)
        first = next((i for i in range(self.list.count()) if self.list.item(i).flags()), -1)
        self.list.setCurrentRow(first)
        if not self.list.count():
            it = QListWidgetItem("Nichts gefunden. Geräte und Modelle stehen links in der Suche.")
            it.setFlags(Qt.ItemFlag.NoItemFlags)
            self.list.addItem(it)

    def run(self):
        it = self.list.currentItem()
        if it and it.flags():
            self.accept()  # erst schließen, die Funktion öffnet vielleicht selbst ein Fenster
            self.found[it.data(ROLE)][0].trigger()

    def eventFilter(self, o, e):
        """Pfeiltasten wandern durch die Liste, während weiter getippt wird."""
        if e.type() == QEvent.Type.KeyPress and e.key() in (Qt.Key.Key_Up, Qt.Key.Key_Down, Qt.Key.Key_PageUp, Qt.Key.Key_PageDown):
            self.list.event(e)
            return True
        return False
