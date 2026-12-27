# Geplante Kameraart bei der Modellwahl vorschlagen: Umsetzungsplan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Ziel:** Wer eine Kamera nur grob als Art setzt (etwa „Dome-Kamera“), bekommt bei „Axis-Modell wählen …“ die Modelle dieser Art vorgeschlagen, egal welche Filter gespeichert sind.

**Aufbau:** Die Art steht schon in `Device.type`, solange kein Katalogmodell gewählt ist. `products.py` übersetzt sie in einen Filterstand. `CatalogView` lädt diesen Stand vorübergehend anstelle des gespeicherten. `ProductDialog` zeigt an, was geplant ist, und nimmt die gespeicherten Filter auf Klick dazu.

**Technik:** Python 3.13, PySide6, pytest mit pytest-qt. Keine neuen Pakete, keine Änderung am Dateiformat.

**Grundlage:** Auftrag von Timon, 27.12.2026: „falls ich vorher im plan nur grob plane welche kamera, welche ‚Art‘ sein soll, soll diese bei der späteren modellwahl vorgeschlagen werden, ungeachtet der vorher ausgewählten filter“

## Festgelegtes Verhalten

| Fall | Verhalten beim Öffnen der Modellwahl |
|---|---|
| Art geplant, kein Katalogmodell | Nur Modelle dieser Art, alle gespeicherten Filter aus |
| Klick auf „Gespeicherte Filter dazunehmen“ | Art bleibt, gespeicherte Filter gelten zusätzlich |
| Filter im Vorschlag geändert oder zurückgesetzt | Gilt nur in diesem Fenster, die gespeicherten Filter bleiben unverändert |
| „Kamera mit Teleobjektiv“ | Filter „Tele“ in allen Bauformen, weil der Katalog keine eigene Bauform dafür hat |
| „Türstation mit Kamera“ | Hinweis, dass der Katalog dafür keine Modelle hat, sonst wie bisher |
| Katalogmodell schon gewählt („Modell wechseln …“) | Wie bisher mit gespeicherten Filtern |
| Mehrere Kameras markiert | Vorschlag nur, wenn alle dieselbe Art und kein Katalogmodell haben, sonst wie bisher |

Nicht enthalten: Die linke Katalogliste bleibt unverändert. Ein grob eingestellter Öffnungswinkel wird beim Übernehmen eines Modells wie bisher durch dessen weitesten Winkel ersetzt.

## Global Constraints

- Grundlage ist 0.7.0 (`7940af7`): Die Katalogansicht liegt in `buildwatch/ui/catalogview.py`, Bauformen sind mehrfach wählbar (`forms`), Laden und Setzen sind schon getrennt (`_saved`, `apply_state`).
- Alle Filter stehen in der Modellwahl rechts (Timon, 27.12.2026, erledigt in 0.7.0). Die Zeile „Geplant ist …“ bleibt zwischen Suche und Liste.
- Oberfläche auf Deutsch, ohne Anrede. Farben und Abstände nur aus `buildwatch/ui/theme.py`.
- Das Repo ist öffentlich: keine Kundendaten. Kein Code nur für Linux.
- Gespeicherte Filter unter `katalog/modellwechsel` behalten Format und Inhalt.
- Tests: `python -m pytest -n4 -q`.

## Review Focus

- **Freitext im Feld „Produkt“** („Dome Eingang“): zählt als grob geplant, ohne die Meldung „… passt nicht zu den eingestellten Filtern“. Test in Aufgabe 3.
- **Gemischte Auswahl** (Dome und PTZ, oder eine mit Modell): kein Vorschlag, der nur zur ersten Kamera passt. Test in Aufgabe 1.
- **Filter im Vorschlag geändert, Fenster geschlossen:** die gespeicherten Filter sind danach unverändert. Test in Aufgabe 2.
- **Gespeicherte Bauform widerspricht der Art** (gespeichert PTZ, geplant Dome): die geplante Art gewinnt auch nach „Gespeicherte Filter dazunehmen“. Test in Aufgabe 2.
- **Geplante Art und gespeicherte Filter ergeben zusammen null Treffer:** Hinweis „Kein Modell passt“, Übernehmen gesperrt. Test in Aufgabe 3.

---

### Aufgabe 1: Geplante Art ermitteln

**Files:**
- Modify: `buildwatch/products.py`
- Test: `tests/test_products.py`

**Interfaces:**
- Consumes: `products.find(name) -> Product | None`, `catalog.get(key).coverage`
- Produces:
  - `products.SUGGEST: dict[str, dict]`, Gerätetyp zu Filterstand im Format der gespeicherten Filter (`forms`, `chips`)
  - `products.planned_type(devices: list[Device]) -> str`, gemeinsamer Gerätetyp oder `""`

- [ ] **Schritt 1: Tests schreiben**

```python
def test_planned_type_only_without_a_catalog_model():
    dome, other, ptz = (catalog.create(k, 0, 0) for k in ("cam_dome", "cam_dome", "cam_ptz"))
    assert products.planned_type([dome]) == products.planned_type([dome, other]) == "cam_dome"
    assert products.planned_type([dome, ptz]) == products.planned_type([]) == ""
    dome.product = "Dome Eingang"  # Freitext ist kein Modell
    assert products.planned_type([dome]) == "cam_dome"
    products.apply(products.find("Axis P3285-LVE 10 mm"), other)
    assert products.planned_type([other]) == products.planned_type([dome, other]) == ""
    assert products.planned_type([catalog.create("switch", 0, 0)]) == ""


def test_every_camera_type_has_a_suggestion_except_the_door_station():
    cams = {k for k, t in catalog.TYPES.items() if t.coverage == "camera"}
    assert cams - set(products.SUGGEST) == {"cam_door"}
    for key, state in products.SUGGEST.items():
        hits = [p for p in products.search(" ".join(state.get("chips", []))) if p.form in state.get("forms", [p.form])]
        assert hits, key
    assert products.SUGGEST["cam_dome"] == {"forms": ["dome"]}
    assert products.SUGGEST["cam_tele"] == {"chips": ["tele"]}
```

- [ ] **Schritt 2:** `python -m pytest tests/test_products.py -q -k "planned or suggestion"`, erwartet: 2 failed, `AttributeError`
- [ ] **Schritt 3: `SUGGEST` und `planned_type` umsetzen.** Zuordnung: `cam_bullet` → bullet, `cam_dome` → dome, `cam_ptz` → ptz, `cam_fisheye` → fisheye, `cam_pano` → pano, `cam_multi` → multi, `cam_tele` → Chip `tele`. Nicht aus `_TYPE` umkehren: Dort zählen auch Box und Modular als Bullet.
- [ ] **Schritt 4:** gleicher Befehl, erwartet: 2 passed
- [ ] **Schritt 5:** `git commit -am "Geplante Kameraart ermitteln"`

### Aufgabe 2: Vorschlag in der Katalogansicht

**Files:**
- Modify: `buildwatch/ui/catalogview.py` (`CatalogView`: `_edited`)
- Test: `tests/test_ui.py`

**Interfaces:**
- Consumes: `products.SUGGEST`
- Produces, alles in `CatalogView`:
  - `suggest(type_key: str) -> bool`: lädt den Filterstand der Art und füllt die Liste neu. `False` ohne Eintrag in `SUGGEST`, dann bleibt alles unverändert.
  - `add_saved() -> None`: nimmt die gespeicherten Filter zu den gerade gesetzten dazu. Bei Widerspruch gewinnt, was gerade gesetzt ist.
  - `has_saved() -> bool`: mindestens ein gespeicherter Filter ist gesetzt.

- [ ] **Schritt 1: Tests schreiben**

```python
def test_suggestion_ignores_and_keeps_saved_filters(win, qtbot):
    from buildwatch.ui.catalogview import CatalogView
    saved = '{"forms": ["ptz"], "chips": ["außen", "4k"], "limits": {"min_mp": 8}, "sort": "name", "flip": true}'
    QSettings().setValue("katalog/modellwechsel", saved)
    v = CatalogView("modellwechsel")
    qtbot.addWidget(v)
    assert v.has_saved() and {p.form for p in listed(v)} == {"ptz"}
    assert v.suggest("cam_dome")
    assert [p.form for p in listed(v)] == ["dome"] * 56
    assert v.sort.currentData() == "name" and v.flip.isChecked()  # Sortierung ist kein Filter
    v.add_saved()
    assert v.forms["dome"].isChecked() and not v.forms["ptz"].isChecked()
    assert v.chips["außen"].isChecked() and v.limits["min_mp"].currentData() == 8
    assert 0 < v.list.count() < 56 and {p.form for p in listed(v)} == {"dome"}
    v.clear()
    assert v.list.count() == 141
    assert QSettings().value("katalog/modellwechsel") == saved


def test_adding_saved_filters_keeps_what_is_set_now(win, qtbot):
    from buildwatch.ui.catalogview import CatalogView
    QSettings().setValue("katalog/modellwechsel", '{"chips": ["außen", "ir"], "limits": {"min_mp": 8}, "angle": [90, 0], "reach": {"500": 4}}')
    v = CatalogView("modellwechsel")
    qtbot.addWidget(v)
    v.suggest("cam_dome")
    v.chips["innen"].setChecked(True)
    v.limits["min_mp"].setCurrentIndex(1)
    v.zones[125].setValue(3)
    v.add_saved()
    assert v.chips["innen"].isChecked() and not v.chips["außen"].isChecked() and v.chips["ir"].isChecked()
    assert v.limits["min_mp"].currentData() == 4 and v.angle[0].value() == 90
    assert v.zones[125].value() == 3 and v.zones[500].value() == 4


def test_suggestion_for_tele_and_door_station(win, qtbot):
    from buildwatch.ui.catalogview import CatalogView
    v = CatalogView("modellwechsel")
    qtbot.addWidget(v)
    v.sort.setCurrentIndex(1)
    assert not v.has_saved() and not v.suggest("cam_door") and v.list.count() == 141
    v.chips["außen"].setChecked(True)  # ohne Vorschlag wird weiter gespeichert
    assert v.has_saved()
    assert v.suggest("cam_tele") and v.chips["tele"].isChecked() and not any(b.isChecked() for b in v.forms.values())
    assert listed(v) and all(p.hfov[1] <= 35 for p in listed(v))
```

- [ ] **Schritt 2:** `python -m pytest tests/test_ui.py -q -k "suggestion or adding"`, erwartet: 3 failed, `AttributeError`
- [ ] **Schritt 3: `_state() -> dict` aus `_edited` lösen:** der gerade gesetzte Stand im Format von `apply_state`.
- [ ] **Schritt 4: `suggest`, `add_saved` und `has_saved` umsetzen.** `self.suggested: dict | None` merkt den Vorschlag. Solange er gesetzt ist, schreibt `_edited` nichts in `QSettings`. Die gespeicherte Sortierung gilt auch im Vorschlag.
- [ ] **Schritt 5:** `python -m pytest tests/test_ui.py -q -k "suggestion or adding or filter"`, erwartet: alles passed, darunter `test_filters_are_remembered_per_place`
- [ ] **Schritt 6:** `git commit -am "Katalogansicht: Vorschlag ohne gespeicherte Filter"`

### Aufgabe 3: Vorschlag im Dialog, Hilfe

**Files:**
- Modify: `buildwatch/ui/devices.py` (`ProductDialog`), `buildwatch/ui/window.py` (`pick_product`, `HELP`), `README.md` (Abschnitt „Gestaltung“)
- Test: `tests/test_ui.py`

**Interfaces:**
- Consumes: `products.planned_type`, `CatalogView.suggest`, `add_saved`, `has_saved`
- Produces: `ProductDialog(parent, current: str = "", norm: str = "iec", planned: str = "")` mit `plan_note: QLabel` und `saved_btn: QPushButton`

Texte:

| Lage | `plan_note` | `saved_btn` „Gespeicherte Filter dazunehmen“ |
|---|---|---|
| Vorschlag, Filter gespeichert | Geplant ist „Dome-Kamera“. Gespeicherte Filter sind aus. | sichtbar |
| nach dem Klick | Geplant ist „Dome-Kamera“. Gespeicherte Filter sind dazugenommen. | verborgen |
| Vorschlag, nichts gespeichert | Geplant ist „Dome-Kamera“. | verborgen |
| Türstation | Für „Türstation mit Kamera“ hat der Katalog keine Modelle. | verborgen |
| `planned` leer | verborgen | verborgen |

- [ ] **Schritt 1: Tests schreiben**

```python
def test_rough_plan_is_suggested_in_the_model_dialog(win, qtbot, monkeypatch):
    from buildwatch.ui import window
    QSettings().setValue("katalog/modellwechsel", '{"forms": ["ptz"], "chips": ["außen"]}')
    with_plan(win)
    d = win.canvas.place_device("cam_dome", 300, 300)
    d.product = "Dome Eingang"
    seen = []

    class Dialog(window.ProductDialog):
        def exec(self):
            seen.append(self)
            return True
    monkeypatch.setattr(window, "ProductDialog", Dialog)
    win.pick_product()
    dlg = seen[0]
    assert dlg.plan_note.text() == "Geplant ist „Dome-Kamera“. Gespeicherte Filter sind aus."
    assert dlg.missing.isHidden() and not dlg.saved_btn.isHidden() and dlg.view.list.count() == 56
    assert products.find(d.product).form == "dome"  # erstes Modell ist vorgewählt und wurde übernommen
    dlg.saved_btn.click()
    assert dlg.plan_note.text().endswith("Gespeicherte Filter sind dazugenommen.") and dlg.saved_btn.isHidden()
    assert dlg.view.forms["dome"].isChecked() and dlg.view.chips["außen"].isChecked()
    win.pick_product()  # Modell steht fest: gespeicherte Filter wie bisher
    assert seen[1].plan_note.isHidden() and seen[1].view.forms["ptz"].isChecked()


def test_model_dialog_for_door_station_and_empty_combination(win, qtbot):
    from buildwatch.ui.devices import ProductDialog
    door = ProductDialog(win, planned="cam_door")
    qtbot.addWidget(door)
    assert door.plan_note.text() == "Für „Türstation mit Kamera“ hat der Katalog keine Modelle."
    assert door.saved_btn.isHidden() and door.view.list.count() == 141
    QSettings().setValue("katalog/modellwechsel", '{"chips": ["radar"]}')
    dome = ProductDialog(win, planned="cam_dome")
    qtbot.addWidget(dome)
    assert dome.ok.isEnabled()
    dome.saved_btn.click()
    assert dome.view.list.count() == 0 and not dome.view.none.isHidden() and not dome.ok.isEnabled()
```

- [ ] **Schritt 2:** `python -m pytest tests/test_ui.py -q -k "rough_plan or door_station_and"`, erwartet: 2 failed
- [ ] **Schritt 3: `ProductDialog` erweitern.** Zeile aus `plan_note` und `saved_btn` (Eigenschaft `link`, `setAutoDefault(False)`) zwischen Suche und `missing`. `suggest(planned)` vor der Vorauswahl aufrufen. Nach `saved_btn` das erste Modell markieren, falls keines markiert ist.
- [ ] **Schritt 4: `pick_product` anpassen:** `planned = products.planned_type(sel)`. Ist er gesetzt, `current=""` übergeben, sonst wie bisher `sel[0].product`.
- [ ] **Schritt 5: Texte ergänzen.** `HELP`, Absatz „Axis-Katalog“, am Ende: „Ist im Plan nur die Art gesetzt, etwa ‚Dome-Kamera‘, schlägt die Modellwahl Modelle dieser Art vor, ohne die gespeicherten Filter.“ README, „Gestaltung“: „Vorschlag zur geplanten Art: `products.SUGGEST`. Neue Kameraarten dort eintragen.“
- [ ] **Schritt 6:** `python -m pytest -n4 -q`, erwartet: alles passed
- [ ] **Schritt 7: Ansehen.** Dialog bei 1040 × 760 hell und dunkel als Bild ausgeben. Die neue Zeile darf weder umbrechen noch abgeschnitten sein.
- [ ] **Schritt 8:** `git commit -am "Modellwahl schlägt die geplante Kameraart vor"`

Die Versionsnummer, der Eintrag in `metainfo.xml` und die Pakete (Flatpak, MSI) folgen mit der nächsten Auslieferung. Vorher `flatpak/pruefen.sh` laufen lassen.
