"""Update des Flatpaks über das Portal des Systems. Die Sandbox bleibt dabei zu.

Flatpak holt die neue Fassung selbst aus der Quelle, aus der BuildWatch installiert ist, und prüft deren GPG-Signatur. BuildWatch
stößt das nur an. Braucht eine Fassung neue Rechte, lehnt das Portal sie ab. Nur unter Linux laden, im MSI fehlt QtDBus.
"""
from __future__ import annotations

from PySide6.QtCore import SLOT, QObject, Signal, Slot
from PySide6.QtDBus import QDBusConnection, QDBusMessage

NAME, ROOT, API = "org.freedesktop.portal.Flatpak", "/org/freedesktop/portal/Flatpak", "org.freedesktop.portal.Flatpak"
RUNNING, EMPTY, DONE, FAILED = range(4)
ASK_MS = 10 * 60_000  # beim ersten Mal fragt das System um Erlaubnis, das darf dauern


class Portal(QObject):
    progress = Signal(int)  # Prozent
    done = Signal()
    empty = Signal()  # Die Quelle kennt noch nichts Neues
    failed = Signal(str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.bus = QDBusConnection.sessionBus()
        self.monitor = ""

    def update(self) -> None:
        if not self.monitor:
            m = QDBusMessage.createMethodCall(NAME, ROOT, API, "CreateUpdateMonitor")
            m.setArguments([{}])
            r = self.bus.call(m, timeout=10_000)
            if r.type() != QDBusMessage.MessageType.ReplyMessage:
                self.failed.emit(r.errorMessage())
                return
            self.monitor = r.arguments()[0].path()
            self.bus.connect(NAME, self.monitor, f"{API}.UpdateMonitor", "Progress", self, SLOT("_moved(QVariantMap)"))
        m = QDBusMessage.createMethodCall(NAME, self.monitor, f"{API}.UpdateMonitor", "Update")
        m.setArguments(["", {}])
        # Nicht warten: Beim ersten Mal fragt das System um Erlaubnis
        self.bus.callWithCallback(m, self, SLOT("_accepted(QDBusMessage)"), SLOT("_refused(QDBusError,QDBusMessage)"), ASK_MS)

    @Slot("QDBusMessage")
    def _accepted(self, _reply) -> None:
        pass  # alles Weitere kommt über „Progress“

    @Slot("QDBusError", "QDBusMessage")
    def _refused(self, error, _message) -> None:
        self.failed.emit(error.message())

    @Slot("QVariantMap")
    def _moved(self, info: dict) -> None:
        status = int(info.get("status", RUNNING))
        if status == DONE:
            self.done.emit()
        elif status == EMPTY:
            self.empty.emit()
        elif status == FAILED:
            self.failed.emit(str(info.get("error_message") or info.get("error") or ""))
        else:
            n = max(int(info.get("n_ops", 1)), 1)
            self.progress.emit(min(100, (int(info.get("op", 0)) * 100 + int(info.get("progress", 0))) // n))
