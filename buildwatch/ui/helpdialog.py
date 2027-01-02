"""Bedienhilfe: Themen links, Text rechts, mit Suche. Bleibt beim Arbeiten offen."""
from __future__ import annotations

import re

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QDialog, QDialogButtonBox, QHBoxLayout, QLineEdit, QListWidget, QListWidgetItem, QTextBrowser, QVBoxLayout

from .widgets import fixed_scroll

ROLE = Qt.ItemDataRole.UserRole


def topics(html: str) -> list[tuple[str, str]]:
    """Zerlegt den Hilfetext in Themen: Überschrift und Text."""
    return [(m[1], m[2].strip()) for m in re.finditer(r"<b>(.*?)</b><br>(.*?)(?=<p><b>|\Z)", html, re.S)]


class HelpDialog(QDialog):
    def __init__(self, parent, html: str):
        super().__init__(parent)
        self.setWindowTitle("Bedienung")
        self.resize(820, 560)
        self.topics = topics(html)
        self.search = QLineEdit(placeholderText="Hilfe durchsuchen, z. B. Zone, Kabel oder Tastatur", clearButtonEnabled=True)
        self.search.setAccessibleName("Hilfe durchsuchen")
        self.list = QListWidget()
        self.list.setAccessibleName("Themen")
        self.list.setFixedWidth(300)
        self.list.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.text = QTextBrowser()
        self.text.setAccessibleName("Hilfetext")
        self.text.document().setDocumentMargin(16)
        fixed_scroll(self.list)
        fixed_scroll(self.text)
        row = QHBoxLayout()
        row.setSpacing(8)
        row.addWidget(self.list)
        row.addWidget(self.text, 1)
        bb = QDialogButtonBox(QDialogButtonBox.StandardButton.Close)
        bb.rejected.connect(self.reject)
        for b in bb.buttons():
            b.setAutoDefault(False)
        box = QVBoxLayout(self)
        box.setContentsMargins(16, 16, 16, 16)
        box.setSpacing(8)
        box.addWidget(self.search)
        box.addLayout(row, 1)
        box.addWidget(bb)
        self.search.textChanged.connect(self.find)
        self.search.returnPressed.connect(self.list.setFocus)
        self.list.currentItemChanged.connect(lambda it, _: it and self._show(it.data(ROLE)))
        self.find("")

    def find(self, text: str):
        """Jedes Wort muss vorkommen, Treffer in der Überschrift stehen vorn."""
        words = text.casefold().split()
        hits = [(not all(w in t.casefold() for w in words), i) for i, (t, b) in enumerate(self.topics) if all(w in f"{t} {b}".casefold() for w in words)]
        self.list.clear()
        for _, i in sorted(hits):
            it = QListWidgetItem(self.topics[i][0])
            it.setData(ROLE, i)
            self.list.addItem(it)
        if hits:
            self.list.setCurrentRow(0)
        else:
            self.text.setHtml("Nichts gefunden. Befehle findet „Funktion suchen“ (F3).")

    def _show(self, i: int):
        title, body = self.topics[i]
        self.text.setHtml(f"<h3>{title}</h3><p style='line-height:135%'>{body}</p>")
