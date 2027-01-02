"""Updates in der Oberfläche: Suche beim Start, Fenster mit Neuerungen, Laden, Prüfen und Installieren."""
from __future__ import annotations

import hashlib
import json
import re
import time
from pathlib import Path

from PySide6.QtCore import QObject, QSettings, QStandardPaths, QTimer, QUrl, Signal
from PySide6.QtGui import QDesktopServices, QGuiApplication, QTextCursor, QTextDocument
from PySide6.QtNetwork import QNetworkAccessManager, QNetworkReply, QNetworkRequest
from PySide6.QtWidgets import QCheckBox, QDialog, QHBoxLayout, QMessageBox, QProgressBar, QTextBrowser, QVBoxLayout

from .. import APP_NAME, __version__, updates
from .widgets import Slot, button, fixed_scroll, label

REACH = "GitHub ist nicht erreichbar. Später noch einmal versuchen."
ODD = "GitHub hat unerwartet geantwortet. Später noch einmal versuchen."
AUTO, LAST = "updates/automatisch", "updates/zuletzt"
DAY = 24 * 3600
SMALL = 1 << 20  # mehr liest das Programm bei Antworten und Listen nicht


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

    def _read(self, url: str, then):
        """Lädt eine kleine Datei und gibt sie an `then`."""
        reply = self._get(url)

        def limit(got, _total):
            if got > SMALL:
                reply.abort()

        def done():
            reply.deleteLater()
            if reply.error() != QNetworkReply.NetworkError.NoError:
                self.failed.emit(REACH)
            else:
                then(bytes(reply.readAll()))
        reply.downloadProgress.connect(limit)
        reply.finished.connect(done)

    def check(self):
        self._read(updates.LATEST, self._checked)

    def _checked(self, data: bytes):
        try:
            r = updates.parse(json.loads(data), self.kind)
            fresh = updates.newer(r.version, __version__)
        except ValueError:
            self.failed.emit(ODD)
            return
        if not fresh:
            self._known()
            self.current.emit()
        elif not r.signed:
            self.failed.emit(f"{APP_NAME} {r.version} ist erschienen, aber noch nicht signiert. Es wird erst danach angeboten.")
        elif not r.name:
            self._known()
            self.found.emit(r)
        else:
            self._read(updates.address(r, updates.SUMS), lambda sums: self._read(
                updates.address(r, updates.SIGNATURE), lambda signature: self._verify(r, sums, signature)))

    def _verify(self, release, sums: bytes, signature: bytes):
        try:
            r = updates.verified(release, sums, signature)
        except ValueError as e:
            self.failed.emit(f"{APP_NAME} {release.version} wird nicht installiert: {e}. Bitte auch nicht von Hand installieren, bevor das geklärt ist.")
            return
        self._known()
        self.found.emit(r)

    def _known(self):
        QSettings().setValue(LAST, int(time.time()))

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
        reply = self.reply = self._get(updates.address(release, release.name))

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


class Notes(QTextBrowser):
    """Neuerungen als Text aus dem Netz: lädt nichts nach und öffnet nur Seiten bei GitHub."""

    def __init__(self, text: str):
        super().__init__()
        self.setAccessibleName("Neuerungen")
        self.setOpenLinks(False)
        self.anchorClicked.connect(self._open)
        self.document().setDocumentMargin(12)
        # Den Abschnitt zum Installieren braucht hier niemand, das macht der Knopf
        text = re.sub(r"^## Installieren\s*$.*?(?=^## |\Z)", "", text, flags=re.M | re.S).strip()
        f = QTextDocument.MarkdownFeature
        self.document().setMarkdown(text or "Keine Angaben zu den Neuerungen.", f.MarkdownDialectGitHub | f.MarkdownNoHTML)
        self.moveCursor(QTextCursor.MoveOperation.Start)  # setMarkdown lässt sie am Ende stehen
        fixed_scroll(self)

    def loadResource(self, kind, name):
        return None  # sonst könnte ein Bildverweis auf Dateien oder Freigaben zugreifen

    def _open(self, url: QUrl):
        if url.scheme() == "https" and url.host() == "github.com" and not url.userInfo():
            QDesktopServices.openUrl(url)


class UpdateDialog(QDialog):
    """Neuerungen, dann mit einem Klick installieren.

    Windows: Paket laden, prüfen, schließen, installieren. Flatpak: Das System aktualisiert aus der signierten Quelle. Kennt die
    Installation die Quelle noch nicht, lädt und prüft BuildWatch das Paket und nennt den Befehl, der auch die Quelle einträgt.
    """

    def __init__(self, window, updater: Updater, release: updates.Release):
        super().__init__(window)
        self.window_, self.updater, self.release = window, updater, release
        self.file: Path | None = None
        self.after = None  # läuft, sobald das Programm zu ist
        self.setWindowTitle("Update")
        self.setMinimumSize(620, 520)
        box = QVBoxLayout(self)
        box.setContentsMargins(16, 16, 16, 16)
        box.setSpacing(8)
        box.addWidget(label(f"{APP_NAME} {release.version} ist da", "heading"))
        size = f" Download {release.size / 1e6:.0f} MB." if release.name else ""
        box.addWidget(label(f"Installiert ist {__version__}.{size}", "muted"))
        self.notes = Notes(release.notes)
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
        self.portal = None
        direct = updater.kind == "flatpak" and updates.SOURCE_KEY.exists()
        self.go = button("Jetzt installieren" if direct or updater.kind == "windows" else "Laden und prüfen",
                         self.start_portal if direct else self.start, primary=True)
        self.go.setEnabled(bool(release.sha256))
        row.addWidget(self.page)
        row.addStretch(1)
        row.addWidget(self.later)
        row.addWidget(self.go)
        box.addLayout(row)
        if not release.sha256:
            self.state.setText("Für diese Installation liegt kein Paket bei. Alle Dateien stehen bei GitHub.")
        updater.progress.connect(self._progress)
        updater.loaded.connect(self._loaded)
        updater.failed.connect(self._failed)
        self.watch = QTimer(self)
        self.watch.timeout.connect(self._replaced)
        if updater.kind == "flatpak" and not self._replaced():
            self.watch.start(2000)  # auch wenn jemand im Terminal oder in der Softwareverwaltung installiert

    def _replaced(self) -> bool:
        if not updates.FLATPAK_REPLACED.exists():
            return False
        self.watch.stop()
        self.updater.stop()
        self.bar.setEnabled(True)
        self.bar.setRange(0, 1000)
        self.bar.setValue(1000)
        self.state.setText("Installiert. Die neue Fassung läuft nach einem Neustart von BuildWatch.")
        self._next("Jetzt neu starten", self._restart)
        return True

    def _restart(self):
        self.after = updates.restart_flatpak
        self.accept()

    def start_portal(self):
        from .portal import Portal  # fehlt im Windows-Paket
        self.go.setEnabled(False)
        self.bar.setEnabled(True)
        self.state.setText("Wird installiert … Beim ersten Mal fragt das System nach der Erlaubnis.")
        if not self.portal:
            self.portal = Portal(self)
            self.portal.progress.connect(lambda percent: self.bar.setValue(percent * 10))
            self.portal.done.connect(self._replaced)
            self.portal.empty.connect(lambda: self._by_hand("Die Update-Quelle bietet diese Fassung hier noch nicht an."))
            self.portal.failed.connect(lambda _why: self._by_hand("Das System hat das Update nicht installiert."))
        self.portal.update()

    def _by_hand(self, why: str):
        if self._replaced():
            return
        self.bar.setValue(0)
        self.bar.setEnabled(False)
        self.state.setText(f"{why} Das Paket laden und einmal mit einem Befehl installieren, der die Quelle gleich mit einträgt.")
        self._next("Laden und prüfen", self.start)

    def start(self):
        self.go.setEnabled(False)
        self.bar.setEnabled(True)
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
            self.state.setText("Geprüft. Zum Installieren schließt sich BuildWatch und startet danach neu. Windows fragt nach der Erlaubnis.")
            self._next("Schließen und installieren", self._close)
            return
        self.state.setText("Geprüft. Den Befehl im Terminal ausführen"
                           + (", danach gehen Updates per Klick." if updates.SOURCE_KEY.exists() else " oder das Paket mit der Softwareverwaltung öffnen."))
        self.page.clicked.disconnect()
        self.page.clicked.connect(lambda *_: self._safe() and QDesktopServices.openUrl(QUrl.fromLocalFile(str(self.file))))
        self.page.setText("Paket öffnen")
        self._next("Befehl kopieren", self._copy)

    def _safe(self) -> bool:
        """Kurz vor der Übergabe noch einmal, die Datei kann seit dem Laden verändert worden sein."""
        if updates.intact(self.file, self.release):
            return True
        self._next("Noch einmal laden", self.start)
        self._failed("Das Paket hat sich seit der Prüfung verändert und wird nicht installiert.")
        return False

    def _copy(self):
        if self._safe():
            try:
                line = updates.flatpak_command(self.file)
            except OSError as e:
                self.state.setText(f"Das Update lässt sich nicht speichern: {e.strerror or e}")
                return
            QGuiApplication.clipboard().setText(line)
            self.go.setText("Befehl kopiert")

    def _close(self):
        if self.window_.others_open():
            self.state.setText("Bitte zuerst die anderen Fenster von BuildWatch schließen. Offene Programme lassen sich nicht ersetzen.")
        elif self._safe():
            self.after = lambda: updates.install_windows(self.file)
            self.accept()

    def _next(self, text: str, slot):
        self.go.clicked.disconnect()
        self.go.clicked.connect(lambda *_: slot())
        self.go.setText(text)
        self.go.setEnabled(True)
        self.go.setFocus()

    def reject(self):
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
