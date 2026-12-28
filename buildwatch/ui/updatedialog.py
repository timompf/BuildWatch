"""Updates in der Oberfläche: Suche beim Start, Fenster mit Neuerungen, Laden und Installieren."""
from __future__ import annotations

import hashlib
import json
import re
import shlex
import time
from pathlib import Path

from PySide6.QtCore import QObject, QProcess, QSettings, QStandardPaths, QTimer, QUrl, Signal
from PySide6.QtGui import QDesktopServices, QGuiApplication
from PySide6.QtNetwork import QNetworkAccessManager, QNetworkReply, QNetworkRequest
from PySide6.QtWidgets import QCheckBox, QDialog, QHBoxLayout, QMessageBox, QProgressBar, QTextBrowser, QVBoxLayout

from .. import APP_NAME, __version__, updates
from .widgets import Slot, button, fixed_scroll, label

AUTO, LAST = "updates/automatisch", "updates/zuletzt"
DAY = 24 * 3600


def folder() -> Path:
    return Path(QStandardPaths.writableLocation(QStandardPaths.StandardLocation.CacheLocation)) / "updates"


class Updater(QObject):
    """Fragt GitHub nach der neuesten Fassung und lädt ihr Paket."""
    found = Signal(object)
    current = Signal()
    failed = Signal(str)
    progress = Signal(int)  # geladene Bytes
    loaded = Signal(object)  # geprüfte Datei

    def __init__(self, parent=None):
        super().__init__(parent)
        self.net = QNetworkAccessManager(self)
        self.kind = updates.kind()
        self.reply = None
        self._stopped = False

    def _get(self, url: str) -> QNetworkReply:
        r = QNetworkRequest(QUrl(url))
        r.setHeader(QNetworkRequest.KnownHeaders.UserAgentHeader, f"{APP_NAME}/{__version__}")
        r.setAttribute(QNetworkRequest.Attribute.RedirectPolicyAttribute, QNetworkRequest.RedirectPolicy.NoLessSafeRedirectPolicy)
        r.setTransferTimeout(30_000)  # ohne Fortschritt, nicht insgesamt
        return self.net.get(r)

    def check(self):
        reply = self._get(updates.LATEST)
        reply.finished.connect(lambda: self._checked(reply))

    def _checked(self, reply):
        reply.deleteLater()
        if reply.error() != QNetworkReply.NetworkError.NoError:
            self.failed.emit("GitHub ist nicht erreichbar. Später noch einmal versuchen.")
            return
        try:
            r = updates.parse(json.loads(bytes(reply.readAll())), self.kind)
            fresh = updates.newer(r.version, __version__)
        except ValueError:
            self.failed.emit("GitHub hat unerwartet geantwortet. Später noch einmal versuchen.")
            return
        QSettings().setValue(LAST, int(time.time()))
        self.found.emit(r) if fresh else self.current.emit()

    def download(self, release: updates.Release):
        try:
            folder().mkdir(parents=True, exist_ok=True)
            for old in folder().iterdir():  # nur das aktuelle Paket aufheben
                old.unlink()
            f = open(folder() / (release.name + ".teil"), "wb")
        except OSError as e:
            self.failed.emit(f"Das Update lässt sich nicht speichern: {e.strerror or e}")
            return
        part, digest, got, why = Path(f.name), hashlib.sha256(), 0, ""
        reply = self.reply = self._get(release.url)

        def read():
            nonlocal got, why
            data = bytes(reply.readAll())
            if why or not data:
                return
            got += len(data)
            digest.update(data)
            try:
                f.write(data)
            except OSError as e:
                why = f"Das Update lässt sich nicht speichern: {e.strerror or e}"
            if got > release.size:
                why = "Die geladene Datei stimmt nicht mit der Veröffentlichung überein und wurde verworfen."
            if why:
                reply.abort()
            else:
                self.progress.emit(got)

        def done():
            nonlocal why
            read()
            self.reply = None
            reply.deleteLater()
            try:
                f.close()
            except OSError as e:
                why = why or f"Das Update lässt sich nicht speichern: {e.strerror or e}"
            if self._stopped:
                part.unlink(missing_ok=True)
                return
            if not why and reply.error() != QNetworkReply.NetworkError.NoError:
                why = "Die Verbindung ist abgebrochen. Noch einmal versuchen."
            if not why and (got != release.size or digest.hexdigest() != release.sha256):
                why = "Die geladene Datei stimmt nicht mit der Veröffentlichung überein und wurde verworfen."
            if why:
                part.unlink(missing_ok=True)
                self.failed.emit(why)
                return
            self.loaded.emit(part.replace(part.with_suffix("")))

        self._stopped = False
        reply.readyRead.connect(read)
        reply.finished.connect(done)

    def stop(self):
        self._stopped = True
        if self.reply:
            self.reply.abort()


def auto_box() -> QCheckBox:
    c = QCheckBox("Einmal am Tag beim Start nach Updates suchen")
    c.setChecked(QSettings().value(AUTO, True, bool))
    c.toggled.connect(lambda on: QSettings().setValue(AUTO, on))
    return c


class UpdateDialog(QDialog):
    """Neuerungen, dann mit einem Klick laden, prüfen, installieren und neu starten."""

    def __init__(self, window, updater: Updater, release: updates.Release):
        super().__init__(window)
        self.window_, self.updater, self.release = window, updater, release
        self.file: Path | None = None
        self.process: QProcess | None = None
        self.after = None  # läuft, sobald das Programm zu ist
        self.setWindowTitle("Update")
        self.setMinimumSize(620, 520)
        box = QVBoxLayout(self)
        box.setContentsMargins(16, 16, 16, 16)
        box.setSpacing(8)
        box.addWidget(label(f"{APP_NAME} {release.version} ist da", "heading"))
        size = f" Download {release.size / 1e6:.0f} MB." if release.url else ""
        box.addWidget(label(f"Installiert ist {__version__}.{size}", "muted"))
        self.notes = QTextBrowser()
        self.notes.setAccessibleName("Neuerungen")
        self.notes.setOpenExternalLinks(True)
        self.notes.document().setDocumentMargin(12)
        # Den Abschnitt zum Installieren braucht hier niemand, das macht der Knopf
        self.notes.setMarkdown(re.sub(r"^## Installieren\s*$.*?(?=^## |\Z)", "", release.notes, flags=re.M | re.S).strip() or "Keine Angaben zu den Neuerungen.")
        fixed_scroll(self.notes)
        box.addWidget(self.notes, 1)
        self.bar = QProgressBar()
        self.bar.setAccessibleName("Fortschritt")
        self.bar.setRange(0, 1000)
        self.bar.setTextVisible(False)
        self.bar.setFixedHeight(8)
        self.bar.setEnabled(False)
        box.addWidget(self.bar)
        self.state = Slot(lines=2)
        box.addWidget(self.state)
        self.auto = auto_box()
        box.addWidget(self.auto)
        row = QHBoxLayout()
        self.page = button("Bei GitHub ansehen", lambda: QDesktopServices.openUrl(QUrl(release.page)))
        self.later = button("Später", self.reject)
        self.go = button("Jetzt installieren", self.start, primary=True)
        self.go.setEnabled(bool(release.url))
        row.addWidget(self.page)
        row.addStretch(1)
        row.addWidget(self.later)
        row.addWidget(self.go)
        box.addLayout(row)
        if not release.url:
            self.state.setText("Für diese Installation liegt kein Paket bei. Alle Dateien stehen bei GitHub.")
        updater.progress.connect(self._progress)
        updater.loaded.connect(self._loaded)
        updater.failed.connect(self._failed)

    def start(self):
        self.go.setEnabled(False)
        self.bar.setEnabled(True)
        if self.file and self.file.exists():
            self._install()
            return
        self.state.setText("Wird geladen …")
        self.updater.download(self.release)

    def _progress(self, got: int):
        self.bar.setValue(got * 1000 // self.release.size)

    def _failed(self, why: str):
        self.state.setText(why)
        self.bar.setValue(0)
        self.bar.setEnabled(False)
        self.go.setText("Noch einmal versuchen")
        self.go.setEnabled(True)

    def _loaded(self, file: Path):
        self.file = file
        self.bar.setValue(1000)
        self._install()

    def _install(self):
        if self.updater.kind == "windows":
            self.state.setText("Zum Installieren schließt sich BuildWatch und startet danach neu. Windows fragt nach der Erlaubnis.")
            self._ask_restart("Schließen und installieren", lambda: updates.install_windows(self.file))
            return
        self.state.setText("Wird installiert …")
        self.bar.setRange(0, 0)
        self.later.setEnabled(False)  # eine laufende Installation lässt sich nicht zurücknehmen
        command = updates.host(updates.flatpak_command(self.file))
        p = self.process = QProcess(self)
        p.setProcessChannelMode(QProcess.ProcessChannelMode.MergedChannels)
        p.finished.connect(lambda code, status: self._installed(code == 0 and status == QProcess.ExitStatus.NormalExit))
        p.errorOccurred.connect(lambda e: e == QProcess.ProcessError.FailedToStart and self._installed(False))
        p.start(command[0], command[1:])

    def _installed(self, ok: bool):
        self.bar.setRange(0, 1000)
        self.later.setEnabled(True)
        if ok:
            self.file.unlink(missing_ok=True)
            self.file = None
            self.bar.setValue(1000)
            self.state.setText(f"{APP_NAME} {self.release.version} ist installiert und gilt ab dem nächsten Start.")
            self._ask_restart("Jetzt neu starten", updates.restart_flatpak)
            return
        self.bar.setValue(0)
        self.bar.setEnabled(False)
        self.state.setText("Die Installation ist fehlgeschlagen. Das Paket ist geladen und geprüft, der kopierte Befehl installiert es im Terminal.")
        why = bytes(self.process.readAll()).decode("utf-8", "replace").strip()
        if why:
            self.notes.setPlainText(why[-4000:])
        self._next("Befehl kopieren", lambda: QGuiApplication.clipboard().setText(shlex.join(updates.flatpak_command(self.file))))

    def _next(self, text: str, slot):
        self.go.clicked.disconnect()
        self.go.clicked.connect(lambda *_: slot())
        self.go.setText(text)
        self.go.setEnabled(True)
        self.go.setFocus()

    def _ask_restart(self, text: str, after):
        def close():
            if self.updater.kind == "windows" and self.window_.others_open():
                self.state.setText("Bitte zuerst die anderen Fenster von BuildWatch schließen. Offene Programme lassen sich nicht ersetzen.")
                return
            self.after = after
            self.accept()
        self._next(text, close)

    def reject(self):
        if self.process and self.process.state() != QProcess.ProcessState.NotRunning:
            return
        self.updater.stop()
        super().reject()


class Updates(QObject):
    """Verbindet Suche, Hinweis über dem Plan und Fenster mit dem Hauptfenster."""

    def __init__(self, window):
        super().__init__(window)
        self.window_ = window
        self.updater = Updater(self)
        self.updater.found.connect(self._found)
        self.updater.current.connect(self._current)
        self.updater.failed.connect(self._failed)
        self.manual = self.busy = False

    def start(self):
        """Beim Programmstart: höchstens einmal am Tag und nur im installierten Programm."""
        s = QSettings()
        if self.updater.kind and s.value(AUTO, True, bool) and abs(time.time() - s.value(LAST, 0, int)) >= DAY:
            QTimer.singleShot(3000, self._search)

    def ask(self):
        self.manual = True
        self.window_.statusBar().showMessage("Nach Updates wird gesucht …", 8000)
        self._search()

    def _search(self):
        if not self.busy:
            self.busy = True
            self.updater.check()

    def _end(self) -> bool:
        manual, self.manual, self.busy = self.manual, False, False
        if manual:
            self.window_.statusBar().clearMessage()
        return manual

    def _found(self, release):
        self.open(release) if self._end() else self._offer(release)

    def _offer(self, release):
        banner = self.window_.banner
        if banner.isVisible():  # andere Hinweise nicht verdrängen
            QTimer.singleShot(20_000, self, lambda: self._offer(release))
            return
        banner.show_text(f"{APP_NAME} {release.version} ist da.", [("Ansehen", lambda: self.open(release)), ("Später", lambda: None)])

    def _current(self):
        if self._end():
            box = QMessageBox(QMessageBox.Icon.Information, "Update", f"{APP_NAME} {__version__} ist aktuell.", QMessageBox.StandardButton.Ok, self.window_)
            box.setCheckBox(auto_box())
            box.exec()

    def _failed(self, why: str):
        if self.busy and self._end():  # sonst kommt die Meldung vom Laden und steht im Fenster
            QMessageBox.warning(self.window_, "Update", why)

    def open(self, release):
        d = UpdateDialog(self.window_, self.updater, release)
        d.exec()
        d.deleteLater()
        if d.after and self.window_.close():  # fragt vorher nach ungespeicherten Änderungen
            d.after()
