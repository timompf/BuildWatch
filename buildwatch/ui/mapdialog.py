"""Karte mit Adresssuche. Der sichtbare Ausschnitt wird mit exaktem Maßstab zum Plan."""
from __future__ import annotations

import json
import math
import time

from PySide6.QtCore import QObject, QPointF, QRectF, QSettings, QStandardPaths, Qt, QTimer, QUrl, QUrlQuery, Signal
from PySide6.QtGui import QColor, QImage, QPainter
from PySide6.QtNetwork import QNetworkAccessManager, QNetworkDiskCache, QNetworkReply, QNetworkRequest
from PySide6.QtWidgets import (QCheckBox, QDialog, QHBoxLayout, QInputDialog, QLineEdit, QListWidget, QListWidgetItem,
                               QMessageBox, QVBoxLayout, QWidget)

from .. import APP_NAME, __version__, geo
from . import render
from .theme import font
from .widgets import Combo, Slot, button

USER_AGENT = f"{APP_NAME}/{__version__} (Linux desktop application)"


class Net(QNetworkAccessManager):
    """Ein Zugang für alle Kartendienste, mit Zwischenspeicher auf der Platte."""

    def __init__(self, parent=None):
        super().__init__(parent)
        cache = QNetworkDiskCache(self)
        cache.setCacheDirectory(QStandardPaths.writableLocation(QStandardPaths.StandardLocation.CacheLocation) + "/karten")
        cache.setMaximumCacheSize(300 * 1024 * 1024)
        self.setCache(cache)

    def request(self, url: QUrl) -> QNetworkRequest:
        r = QNetworkRequest(url)
        r.setHeader(QNetworkRequest.KnownHeaders.UserAgentHeader, USER_AGENT)
        r.setAttribute(QNetworkRequest.Attribute.CacheLoadControlAttribute, QNetworkRequest.CacheLoadControl.PreferCache)
        # Über HTTP/2 weisen Landesdienste viele gleichzeitige Kacheln ab
        r.setAttribute(QNetworkRequest.Attribute.Http2AllowedAttribute, False)
        r.setTransferTimeout(20000)
        return r


class AltFetch(QObject):
    """Holt dieselbe Fläche eines Plans aus der anderen Ansicht: Luftbild zur Karte, Karte zum Luftbild."""
    done = Signal(object, str, str)  # Bild oder None, Quellenangabe, Fehler

    def __init__(self, net: Net, ref: geo.GeoRef, w: int, h: int, aerial: bool, parent=None):
        super().__init__(parent)
        self.net, self.ref, self.w, self.h = net, ref, w, h
        self.jobs: list = []
        self.left = 0
        self.over = False
        if not aerial:
            self.load(geo.source("osm"))
            return
        lat, lon = geo.unproject(ref.x + w / 2 * ref.per_px, ref.y - h / 2 * ref.per_px)
        url = QUrl(geo.NOMINATIM.replace("/search", "/reverse"))
        uq = QUrlQuery()
        for k, v in dict(lat=f"{lat:.6f}", lon=f"{lon:.6f}", format="jsonv2", addressdetails="1", zoom="10").items():
            uq.addQueryItem(k, v)
        url.setQuery(uq)
        reply = net.get(net.request(url))
        reply.finished.connect(lambda: self._state(reply))

    def _end(self, img: QImage | None, attribution: str = "", error: str = ""):
        if not self.over:
            self.over = True
            self.done.emit(img, attribution, error)

    def _state(self, reply: QNetworkReply):
        reply.deleteLater()
        if reply.error() != QNetworkReply.NetworkError.NoError:
            self._end(None, error=reply.errorString())
            return
        try:
            places = geo.parse_places(f"[{bytes(reply.readAll().data()).decode('utf-8', 'replace')}]")
        except ValueError:
            self._end(None, error="Der Suchdienst hat keine lesbare Antwort geliefert.")
            return
        s = geo.aerial_for(places[0].state) if places else None
        if s:
            self.load(s)
        else:
            self._end(None, error="Luftbilder gibt es nur für Orte in Deutschland.")

    def load(self, s: geo.Source):
        self.source = s
        self.scale, self.z = geo.fit_tiles(self.ref, self.w, self.h, s)
        r, k = self.ref, self.ref.per_px
        self.image = QImage(round(self.w * self.scale), round(self.h * self.scale), QImage.Format.Format_RGB32)
        self.image.fill(0xFFFFFFFF)
        x0, y0 = geo.tile_at(r.x, r.y, self.z)
        x1, y1 = geo.tile_at(r.x + self.w * k, r.y - self.h * k, self.z)
        keys = [(x, y) for y in range(y0, y1 + 1) for x in range(x0, x1 + 1)]
        self.left = len(keys)
        for key in keys:
            self._get(key, True)

    def _get(self, key, again: bool):
        req = self.net.request(QUrl(self.source.tile_url(*key, self.z)))
        reply = self.net.get(req)
        reply.finished.connect(lambda: self._tile(key, reply, again))

    def _tile(self, key, reply: QNetworkReply, again: bool):
        reply.deleteLater()
        if self.over:
            return
        img = QImage.fromData(reply.readAll())
        if img.isNull():
            if again:  # überlastete Dienste antworten oft beim zweiten Mal
                self._get(key, False)
            else:
                self._end(None, error=reply.errorString() if reply.error() != QNetworkReply.NetworkError.NoError
                          else "Der Dienst liefert hier kein Bild.")
            return
        self._draw(key, img)
        self.left -= 1
        if not self.left:
            self._end(self.image, self.source.attribution)

    def _draw(self, key, img: QImage):
        x0, y0, x1, y1 = geo.tile_bbox(*key, self.z)
        fx, fy = self.image.width() / self.w / self.ref.per_px, self.image.height() / self.h / self.ref.per_px
        # gerundete Kanten, damit zwischen den Kacheln keine Fugen bleiben
        left, right = round((x0 - self.ref.x) * fx), round((x1 - self.ref.x) * fx)
        top, bottom = round((self.ref.y - y1) * fy), round((self.ref.y - y0) * fy)
        p = QPainter(self.image)
        try:
            p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
            p.drawImage(QRectF(left, top, right - left, bottom - top), img)
        finally:
            p.end()


class MapView(QWidget):
    moved = Signal()
    tile_failed = Signal(str)

    def __init__(self, net: Net):
        super().__init__()
        self.net = net
        self.source = geo.SOURCES[0]
        self.zoom = 6
        self.center = geo.project(51.2, 10.4)
        self.tiles: dict = {}
        self.pending: dict = {}
        self.errors: set = set()
        self._drag = None
        self.setMinimumSize(720, 480)
        self.setMouseTracking(True)
        self.setCursor(Qt.CursorShape.OpenHandCursor)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setAccessibleName("Karte")
        self._load = QTimer(self, singleShot=True, interval=90)
        self._load.timeout.connect(self._fetch)

    def set_source(self, s: geo.Source) -> None:
        self.source = s
        old, self.pending = self.pending, {}  # abort() meldet sich sofort, dann darf nichts mehr eingetragen sein
        for r in old.values():
            r.abort()
        self.tiles.clear()
        self.errors.clear()
        self.zoom = min(self.zoom, s.max_zoom)
        self._changed()

    def go(self, lat: float, lon: float, zoom: int) -> None:
        self.center = geo.project(lat, lon)
        self.zoom = min(zoom, self.source.max_zoom)
        self._changed()

    def _changed(self):
        self._load.start()
        self.moved.emit()
        self.update()

    @property
    def per_px(self) -> float:
        return geo.merc_per_px(self.zoom)

    def ref(self) -> geo.GeoRef:
        k = self.per_px
        return geo.GeoRef(self.center[0] - self.width() / 2 * k, self.center[1] + self.height() / 2 * k, k)

    def m_per_px(self) -> float:
        return geo.ground_m_per_px(geo.unproject(*self.center)[0], self.zoom)

    def _visible(self):
        r = self.ref()
        w, h = self.width() * self.per_px, self.height() * self.per_px
        x0, y0 = geo.tile_at(r.x, r.y, self.zoom)
        x1, y1 = geo.tile_at(r.x + w, r.y - h, self.zoom)
        n = 2**self.zoom
        for ty in range(max(y0, 0), min(y1, n - 1) + 1):
            for tx in range(max(x0, 0), min(x1, n - 1) + 1):
                yield self.zoom, tx, ty

    def _fetch(self):
        """Nur sichtbare Kacheln laden, so verlangen es die Betreiber."""
        want = set(self._visible())
        for k in [k for k in self.pending if k not in want]:
            self.pending.pop(k).abort()
        for k in want:
            if k in self.tiles or k in self.pending or k in self.errors:
                continue
            z, x, y = k
            reply = self.net.get(self.net.request(QUrl(self.source.tile_url(x, y, z))))
            self.pending[k] = reply
            reply.finished.connect(lambda k=k, reply=reply: self._done(k, reply))
        if len(self.tiles) > 600:
            for k in [k for k in self.tiles if k not in want][:300]:
                del self.tiles[k]

    def _done(self, k, reply: QNetworkReply):
        reply.deleteLater()
        if self.pending.get(k) is not reply:
            return
        del self.pending[k]
        img = QImage.fromData(reply.readAll())
        if img.isNull():
            self.errors.add(k)
            self.tile_failed.emit(reply.errorString() if reply.error() != QNetworkReply.NetworkError.NoError
                                  else "Der Dienst liefert hier kein Bild.")
        else:
            self.tiles[k] = img
        self.update()

    def retry(self):
        self.errors.clear()
        self._fetch()

    @property
    def complete(self) -> bool:
        return all(k in self.tiles for k in self._visible())

    def paint_map(self, p: QPainter) -> None:
        p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        r, k = self.ref(), self.per_px
        for key in self._visible():
            z, x, y = key
            x0, _, _, y1 = geo.tile_bbox(x, y, z)
            target = QRectF(round((x0 - r.x) / k), round((r.y - y1) / k), geo.TILE, geo.TILE)
            if key in self.tiles:
                p.drawImage(target, self.tiles[key])
                continue
            for up in range(1, 6):  # gröbere Kachel als Platzhalter
                parent = (z - up, x >> up, y >> up)
                if parent in self.tiles:
                    im = self.tiles[parent]
                    n = im.width() / 2**up
                    p.drawImage(target, im, QRectF((x % 2**up) * n, (y % 2**up) * n, n, n))
                    break

    def paintEvent(self, _):
        p = QPainter(self)
        p.fillRect(self.rect(), QColor("#DDE4E8"))
        self.paint_map(p)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(255, 255, 255, 225))
        p.drawRoundedRect(QRectF(10, self.height() - 46, 176, 36), 4, 4)
        render.draw_scale_bar(p, 18, self.height() - 17, 150, self.m_per_px())
        p.setFont(font(11))
        w = p.fontMetrics().horizontalAdvance(self.source.attribution) + 14
        box = QRectF(self.width() - w, self.height() - 20, w, 20)
        p.fillRect(box, QColor(255, 255, 255, 225))
        p.setPen(QColor("#1A2A37"))
        p.drawText(box, Qt.AlignmentFlag.AlignCenter, self.source.attribution)

    def resizeEvent(self, _):
        self._changed()

    def mousePressEvent(self, e):
        self._drag = (e.position(), self.center)
        self.setCursor(Qt.CursorShape.ClosedHandCursor)

    def mouseMoveEvent(self, e):
        if self._drag:
            d = e.position() - self._drag[0]
            self.center = (self._drag[1][0] - d.x() * self.per_px, self._drag[1][1] + d.y() * self.per_px)
            self._changed()

    def mouseReleaseEvent(self, _):
        self._drag = None
        self.setCursor(Qt.CursorShape.OpenHandCursor)

    _wheel = 0

    def wheelEvent(self, e):
        self._wheel += e.angleDelta().y()
        if abs(self._wheel) >= 120:
            self.zoom_by(1 if self._wheel > 0 else -1, e.position())
            self._wheel = 0

    def mouseDoubleClickEvent(self, e):
        self.zoom_by(1, e.position())

    def zoom_by(self, step: int, pos: QPointF | None = None):
        z = min(max(self.zoom + step, 3), self.source.max_zoom)
        if z == self.zoom:
            return
        pos = pos or QPointF(self.width() / 2, self.height() / 2)
        dx, dy = pos.x() - self.width() / 2, pos.y() - self.height() / 2
        k0, k1 = self.per_px, geo.merc_per_px(z)
        self.center = (self.center[0] + dx * (k0 - k1), self.center[1] - dy * (k0 - k1))
        self.zoom = z
        self._changed()

    def keyPressEvent(self, e):
        step = {Qt.Key.Key_Left: (-80, 0), Qt.Key.Key_Right: (80, 0), Qt.Key.Key_Up: (0, 80), Qt.Key.Key_Down: (0, -80)}.get(e.key())
        if step:
            self.center = (self.center[0] + step[0] * self.per_px, self.center[1] + step[1] * self.per_px)
            self._changed()
        elif e.key() in (Qt.Key.Key_Plus, Qt.Key.Key_Minus):
            self.zoom_by(1 if e.key() == Qt.Key.Key_Plus else -1)
        else:
            super().keyPressEvent(e)


class MapDialog(QDialog):
    """Nach `exec()` stehen in `result_*` Bild, Lage, Maßstab und Gebäude."""

    def __init__(self, parent=None, net: Net | None = None):
        super().__init__(parent)
        self.setWindowTitle("Karte")
        self.resize(1180, 800)
        self.net = net or Net(self)
        self.settings = QSettings()
        self.state = ""
        self._last_search = 0.0
        self.image: QImage | None = None
        self.buildings: list = []
        self.place_name = ""
        self.view = MapView(self.net)
        self.search = QLineEdit(placeholderText="Adresse suchen, z. B. Marktplatz 1, Bremen", clearButtonEnabled=True)
        self.search.setAccessibleName("Adresse")
        self.search.returnPressed.connect(self.find)
        self.kind = Combo()
        for s in geo.SOURCES:
            self.kind.addItem(s.name, s.key)
        self.kind.addItem("Eigene Karte …", "eigene")
        self.kind.setFixedWidth(272)
        self.kind.currentIndexChanged.connect(self._pick_source)
        self.results = QListWidget(self)  # liegt über der Karte, damit der Ausschnitt beim Suchen gleich bleibt
        self.results.setObjectName("popup")
        self.results.hide()
        self.results.itemActivated.connect(self._goto)
        self.results.itemClicked.connect(self._goto)
        self.info = Slot(2, align=Qt.AlignmentFlag.AlignVCenter)
        self.with_buildings = QCheckBox("Gebäudeumrisse als Hindernisse übernehmen (aus OpenStreetMap)")
        self.with_buildings.setChecked(True)
        self.accept_btn = button("Ausschnitt als Plan übernehmen", self.take, primary=True)
        self.aerial = button("Luftbild", self._to_aerial)
        self.aerial.setToolTip("Amtliches Luftbild des Bundeslands zeigen")
        self.aerial.setEnabled(False)
        for b in (self.accept_btn, self.aerial):
            b.setAutoDefault(False)

        top = QHBoxLayout()
        top.addWidget(self.search, 1)
        find = button("Suchen", self.find)
        find.setAutoDefault(False)
        top.addWidget(find)
        top.addWidget(self.aerial)
        top.addWidget(self.kind)
        bottom = QHBoxLayout()
        bottom.addWidget(self.info, 1)
        self.cancel_btn = cancel = button("Abbrechen", self.reject)
        cancel.setAutoDefault(False)
        bottom.addWidget(cancel)
        bottom.addWidget(self.accept_btn)
        box = QVBoxLayout(self)
        box.addLayout(top)
        box.addWidget(self.view, 1)
        box.addWidget(self.with_buildings)
        box.addLayout(bottom)
        self.view.moved.connect(self._update_info)
        self.view.tile_failed.connect(lambda t: self._message(f"Kartenbild fehlt: {t}", True))
        last = self.settings.value("karte/lage")
        if last:
            try:
                lat, lon, z, self.state = json.loads(last)
                self.view.go(lat, lon, z)
                self.aerial.setEnabled(bool(geo.aerial_for(self.state)))
            except (ValueError, TypeError):
                pass
        self._update_info()
        self.search.setFocus()

    def _place_results(self):
        v = self.view.geometry()
        self.results.setGeometry(v.left(), v.top(), v.width(), min(168, v.height()))
        self.results.raise_()

    def resizeEvent(self, e):
        super().resizeEvent(e)
        self.layout().activate()
        self._place_results()

    def _message(self, text: str, bad: bool = False):
        self.info.setText(text)
        self.info.setObjectName("bad" if bad else "muted")
        self.info.style().polish(self.info)

    def _update_info(self):
        k = self.view.m_per_px()
        ok = k <= 1.0
        if not self.view.isEnabled():
            return
        self.accept_btn.setEnabled(ok)
        w, h = self.view.width() * k, self.view.height() * k
        self._message(f"Ausschnitt {w:.0f} × {h:.0f} m, 1 Pixel = {k * 100:.0f} cm" if ok
                      else "Näher heranzoomen, um den Ausschnitt zu übernehmen")

    # --- Suche ---
    def find(self):
        q = self.search.text().strip()
        if not q:
            return
        wait = 1.1 - (time.monotonic() - self._last_search)  # Nominatim erlaubt eine Anfrage je Sekunde
        if wait > 0:
            QTimer.singleShot(int(wait * 1000), self.find)
            return
        self._last_search = time.monotonic()
        url = QUrl(geo.NOMINATIM)
        uq = QUrlQuery()
        for k, v in dict(q=q, format="jsonv2", addressdetails="1", limit="8").items():
            uq.addQueryItem(k, v.replace("+", "%2B").replace("&", "%26"))
        uq.addQueryItem("accept-language", "de")
        url.setQuery(uq)
        self._message("Suche läuft …")
        reply = self.net.get(self.net.request(url))
        reply.finished.connect(lambda: self._found(reply))

    def _found(self, reply: QNetworkReply):
        reply.deleteLater()
        if reply.error() != QNetworkReply.NetworkError.NoError:
            self._message(f"Suche nicht möglich: {reply.errorString()}", True)
            return
        try:
            places = geo.parse_places(bytes(reply.readAll().data()).decode("utf-8", "replace"))
        except ValueError:
            self._message("Der Suchdienst hat keine lesbare Antwort geliefert.", True)
            return
        self.results.clear()
        for pl in places:
            it = QListWidgetItem(pl.name)
            it.setData(Qt.ItemDataRole.UserRole, pl)
            self.results.addItem(it)
        self._place_results()
        self.results.setVisible(len(places) > 1)
        if not places:
            self._message("Keine Adresse gefunden. Schreibweise prüfen oder den Ort ergänzen.", True)
        elif len(places) == 1:
            self._go(places[0])
        else:
            self._message(f"{len(places)} Treffer, bitte einen auswählen")

    def _goto(self, item):
        self._go(item.data(Qt.ItemDataRole.UserRole))
        self.results.hide()

    def _go(self, pl: geo.Place):
        self.state = pl.state
        self.place_name = pl.short or geo.short_name(pl.name, {})
        self.aerial.setEnabled(bool(geo.aerial_for(self.state)))
        if self.view.source.key.startswith("dop-"):
            self._to_aerial()
        self.view.go(pl.lat, pl.lon, 19)

    def _to_aerial(self):
        s = geo.aerial_for(self.state)
        if s:
            self.kind.setCurrentIndex(self.kind.findData(s.key))

    def _pick_source(self, _):
        key = self.kind.currentData()
        if key != "eigene":
            self.view.set_source(geo.source(key))
            return
        old = self.settings.value("karte/eigene", "")
        text, ok = QInputDialog.getText(self, "Eigene Karte", "Adresse mit {x} {y} {z} oder WMS mit {bbox} {w} {h}:", text=old)
        s = geo.custom_source(text) if ok else None
        if s:
            self.settings.setValue("karte/eigene", text)
            self.view.set_source(s)
        else:
            if ok:
                QMessageBox.warning(self, "Eigene Karte", "Die Adresse muss mit https:// beginnen und die Platzhalter enthalten.")
            self.kind.setCurrentIndex(0)

    # --- Übernehmen ---
    def take(self):
        if not self.view.complete:
            self.view.retry()
            r = QMessageBox.question(self, "Karte", "Einige Kartenbilder fehlen noch. Trotzdem übernehmen?")
            if r != QMessageBox.StandardButton.Yes:
                return
        v = self.view
        self.accept_btn.setEnabled(False)
        self.georef = v.ref()
        self.m_per_px = v.m_per_px()
        lat, lon = geo.unproject(*v.center)
        self.settings.setValue("karte/lage", json.dumps([lat, lon, v.zoom, self.state]))
        # Kacheln haben im WMS die doppelte Auflösung, die bleibt erhalten
        f = 2 if v.source.is_wms else 1
        img = QImage(v.width() * f, v.height() * f, QImage.Format.Format_RGB32)
        img.fill(0xFFFFFFFF)
        p = QPainter(img)
        p.scale(f, f)
        v.paint_map(p)
        p.end()
        self.image = img
        self.georef = geo.GeoRef(self.georef.x, self.georef.y, self.georef.per_px / f)
        self.m_per_px /= f
        self.attribution = v.source.attribution
        if not self.with_buildings.isChecked():
            self.accept()
            return
        for w in self.findChildren(QWidget):  # der Ausschnitt steht jetzt fest
            if w.parent() is self and w not in (self.info, self.cancel_btn):
                w.setEnabled(False)
        self._message("Gebäudeumrisse werden geladen …")
        self._load_buildings(img.width(), img.height(), [*geo.OVERPASS] * 2)  # überlastete Dienste antworten oft beim zweiten Mal

    def _load_buildings(self, w: int, h: int, services: list[str]):
        req = self.net.request(QUrl(services.pop(0)))
        req.setTransferTimeout(12000)
        req.setHeader(QNetworkRequest.KnownHeaders.ContentTypeHeader, "application/x-www-form-urlencoded")
        body = "data=" + bytes(QUrl.toPercentEncoding(geo.buildings_query(self.georef.bbox_latlon(w, h))).data()).decode()
        reply = self.net.post(req, body.encode())
        reply.finished.connect(lambda: self._got_buildings(reply, w, h, services))

    def _got_buildings(self, reply, w: int, h: int, services: list[str]):
        reply.deleteLater()
        try:
            if reply.error() != QNetworkReply.NetworkError.NoError:
                raise ValueError(reply.errorString())
            self.buildings = geo.parse_buildings(bytes(reply.readAll().data()).decode("utf-8", "replace"), self.georef)
            if self.buildings and "OpenStreetMap" not in self.attribution:
                self.attribution += ", Gebäude © OpenStreetMap-Mitwirkende"
        except ValueError as e:
            if not self.isVisible():
                return
            if services:
                self._load_buildings(w, h, services)
                return
            QMessageBox.information(self, "Karte", f"Die Gebäudeumrisse sind gerade nicht abrufbar ({e}).\n"
                                    "Der Kartenausschnitt wird ohne sie übernommen.")
        self.accept()
