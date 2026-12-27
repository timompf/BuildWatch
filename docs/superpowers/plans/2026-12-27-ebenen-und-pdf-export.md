# Ebenen ordnen und alle Geschosse ausgeben: Umsetzungsplan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Ziel:** Jedes Element im Plan ist gezielt greifbar, sperrbar und ausblendbar, und die PDF-Ausgabe druckt jedes Geschoss und jede Planart auf ein eigenes Blatt.

**Aufbau:** Teil A (Aufgaben 1 bis 6) ordnet die Elemente in feste Ebenen. `layers.py` kennt Reihenfolge, Sperren und Ausblenden, `ui/picking.py` die Treffer unter dem Mauszeiger, `ui/layertree.py` den Baum in der rechten Spalte. Teil B (Aufgaben 7 bis 11) trennt die Blattauswahl (`plansets.py`, ohne Qt) vom Zeichnen (`ui/report.py`) und vom Fenster (`ui/printdialog.py`). Jeder Teil ist ein eigener Pull Request und allein lauffähig, B baut auf A auf.

**Technik:** Python 3.13, PySide6 (nur Essentials), pytest mit pytest-qt. Keine neuen Pakete.

**Grundlage:** Auftrag von Timon, 27.12.2026: „baue ein, dass die kameras, zonen, gebäude, etc. in ihren ebenen sinnvoll angeordnet sind, so dass ich sie antändig bedienen kann. beim pdf-export möchte ich alle etagen/ebenen exportieren können, auf mehreren seiten. bau beide funktionen weiter aus, so dass dort keine funktion mehr vermisst werden kann“

## Heutiger Stand, nachgestellt an 1.2.0 (`829b168`)

| Fall | Heute |
|---|---|
| Klick auf eine Zone, die in einem Gebäude liegt | wählt das Gebäude |
| Klick auf eine kleine Zone in einer großen | wählt die große, wenn sie später gezeichnet wurde |
| Klick in eine freie Fläche | trifft sie nur am Rand |
| Ziehen in einer Fläche | verschiebt Gebäude oder Zone, auch aus Versehen |
| PDF, nur ein Geschoss belegt | ein Blatt „alle Geschosse“, leere Geschosse fehlen |
| PDF, Auswahl von Blättern, Planart, Papier, Maßstab | gibt es nicht, immer A3 quer |

## Festgelegtes Verhalten

### Teil A: Ebenen

Reihenfolge von oben nach unten, beim Zeichnen, beim Anklicken und im Baum gleich:
Notizen, Texte, Kameras und Schilder, Netzwerk und Technik, Einbruch, Brand, Zutritt, Kabel, Wände, (Sichtbereiche), Privatbereiche, Überwachungszonen, Freie Flächen, Gebäude.

| Thema | Verhalten |
|---|---|
| Flächen ineinander | Die kleinste liegt oben. Reihenfolge von Hand über „In den Vordergrund“ und „In den Hintergrund“ |
| Verdecktes wählen | Noch ein Klick auf dieselbe Stelle wählt das nächste darunter. Rechtsklick, „Hier auswählen“ listet alles an dieser Stelle |
| Ziehen in einer Fläche | Verschiebt sie nur, wenn sie schon gewählt ist, sonst zieht es den Auswahlrahmen auf. Am Rand greifen geht immer |
| Sperren | Element, Ebene eines Geschosses oder ganzes Geschoss. Gesperrtes ist im Plan nicht greifbar und lässt sich nicht verschieben oder löschen. Im Baum bleibt es wählbar, rechts bleiben seine Werte änderbar |
| Ausblenden | Dieselben drei Stufen. Gilt für Plan, Bild und PDF, nie für Berechnung, Listen und das Fenster „Dokumente“ |
| Gewähltes Geschoss | Wird immer gezeichnet, auch wenn sein Auge aus ist |
| Baum | Reiter „Ebenen“ ersetzt „Liste“: Geschoss, Ebene, Element, mit Suche, Auge, Schloss, Umbenennen, Ziehen auf ein anderes Geschoss |

```
┌ Eigenschaften │ Ebenen │ Auswertung ┐
│ Suchen …              [Alles zeigen] │
│ ▾ Innenraum EG          4      👁 🔓 │
│   ▾ Kameras             2      👁 🔓 │
│       K01        P3285-LVE 18 m 👁 🔓 │
│   ▸ Überwachungszonen   1      👁 🔓 │
│ ▾ Außen                 9      👁 🔓 │
│   ▸ Gebäude             6      👁 🔒 │
└──────────────────────────────────────┘
```

### Teil B: PDF

| Thema | Verhalten |
|---|---|
| Blattauswahl | Tabelle: je Plan eine Zeile „Alle Geschosse“ und eine je Geschoss, Spalten sind die Planarten. Voreinstellung: jede Zeile als Gesamtplan, auch leere Geschosse |
| Planarten | Gesamtplan, Kameraplan, Zonenplan, Kabelplan, Montageplan, Einbruch/Brand/Zutritt |
| Papier | A4 bis A0, quer, hoch oder automatisch (größerer Planmaßstab gewinnt) |
| Maßstab | Automatisch oder fest. Passt ein fester nicht aufs Blatt, wird der Plan mit 10 mm Überlappung auf Teile A1, A2, B1 … verteilt |
| Beilagen | Blattverzeichnis (nur ab zwei Planblättern), Notizliste, Geräteliste, Kabelliste, Technik, je abwählbar |
| Ausgabe | Eine PDF, eine PDF je Blatt, ein PNG je Blatt |
| Merken | Die Auswahl steht im Projekt. Neue Geschosse sind automatisch dabei |

Nicht enthalten: PDF-Lesezeichen (kann `QPdfWriter` nicht), Druck direkt auf den Drucker (Paket fehlt), freie Bildausschnitte, Planarten in den Kundendokumenten.

## Global Constraints

- Neue Felder haben Vorgaben, alte `.buildwatch`-Dateien öffnen unverändert, `store.FORMAT` bleibt 1. Unbekannte Werte in den neuen Feldern werden verworfen, nie mit Fehler beantwortet.
- Oberfläche deutsch, ohne Anrede. Farben und Abstände nur aus `ui/theme.py`.
- Festes Raster nach README „Gestaltung“: sperren statt ausblenden, `Slot`, `cells`, `fixed_scroll`. `tests/test_raster.py` bleibt grün.
- `QPainter` immer mit `try/finally` beenden. Flächen nur mit `coverage.merge`, `common`, `minus` verrechnen.
- Kein Code nur für Linux, keine Kundendaten im Repo, keine neue Versionsnummer.
- Tests: `python -m pytest -n4 -q`, Ausgangsstand 466 bestanden.

## Review Focus

- **Gewählte Kamera liegt über einer Zone, Doppelklick:** ein Doppelklick schaltet nicht zum Element darunter weiter. Test in Aufgabe 3.
- **Element gilt für mehrere Geschosse, eines davon ist ausgeblendet:** es bleibt auf den übrigen sichtbar. Test in Aufgabe 1.
- **Löschen einer gemischten Auswahl mit Gesperrtem:** Gesperrtes bleibt, die Statuszeile nennt es. Test in Aufgabe 4.
- **Plan ohne Maßstab bei festem Blattmaßstab:** er wird eingepasst, nicht zerteilt und nicht weggelassen. Test in Aufgabe 8.
- **Geschossname mit `/` oder zwei gleiche Namen bei „je Blatt eine Datei“:** gültige, eindeutige Dateinamen, nichts wird überschrieben. Test in Aufgabe 11.

---

# Teil A: Ebenen

### Task 1: Ebenen, Sperren und Ausblenden im Modell

**Files:**
- Create: `buildwatch/layers.py`
- Modify: `buildwatch/model.py` (`Sheet`, `Obstacle`), `buildwatch/floors.py` (`buildings_in`), `buildwatch/ui/doc.py` (`remove_floor`)
- Test: `tests/test_layers.py`

**Interfaces:**
- Consumes: `model.floors_of(e)`, `catalog.get(type).group`
- Produces:
  - `Sheet.hidden: list[str]`, `Sheet.locked: list[str]`. Schlüssel: Element-ID, `"@<Geschoss>"` oder `"@<Geschoss>/<Ebene>"`, „Außen“ ist `"@"`.
  - `Sheet.order: dict` (Element-ID zu ganzer Zahl, fehlend 0), `Obstacle.name: str = ""`
  - `Sheet.prune() -> None`: wirft Schlüssel ohne Element, Geschoss oder Ebene weg. Aufruf in `check`, `remove` und am Ende von `Doc.remove_floor`.
  - `layers.LAYERS: tuple[tuple[str, str], ...]` von oben nach unten, `layers.of(e) -> str`, `layers.key(floor: str, layer: str = "") -> str`
  - `layers.has(keys: list[str], e, floor: str) -> bool`: Element, seine Ebene oder sein Geschoss steht in `keys`
  - `layers.is_locked(sheet, e) -> bool`: auf irgendeinem seiner Geschosse gesperrt
  - `layers.visible(sheet, floor: str | None) -> Sheet`: Kopie ohne Ausgeblendetes. `floor` ist das gewählte Geschoss, sein eigener Schlüssel `"@<floor>"` zählt nicht. Gilt ein Element noch auf anderen Geschossen, bekommt die Kopie nur diese als `floor` und `also`.
  - `layers.stacked(sheet, items: list) -> list` von unten nach oben: Ebene, dann `order`, dann Fläche absteigend, dann bisherige Reihenfolge

Schlüssel der Ebenen: `notes, texts, video, net, intrusion, fire, access, cables, walls, private, zones, areas, buildings`. `private` und `zones` nach `Zone.kind`, `walls` sind Wand, Glas, Hecke.

- [ ] **Schritt 1: Tests schreiben**

```python
from buildwatch import floors, layers
from buildwatch.model import Note, Obstacle, Sheet, Zone
from test_floors import cam, house

def ring(x, y, w, h): return [(x, y), (x + w, y), (x + w, y + h), (x, y + h)]

def test_every_element_has_a_layer():
    s = house()
    assert layers.of(s.obstacles[0]) == "buildings" and layers.of(cam(s, 1, 1)) == "video"
    assert layers.of(Zone(kind="private")) == "private" and layers.of(Note(numbered=True)) == "notes"
    assert [k for k, _ in layers.LAYERS][-1] == "buildings"

def test_small_areas_lie_on_top_until_moved_by_hand():
    s = Sheet(width=900, height=700)
    small, big = Zone(points=ring(10, 10, 20, 20)), Zone(points=ring(0, 0, 500, 500))
    s.zones = [small, big]
    assert layers.stacked(s, s.zones) == [big, small]
    s.order = {big.id: 1}
    assert layers.stacked(s, s.zones) == [small, big]

def test_hidden_floor_keeps_shared_elements_elsewhere():
    s = house()
    w = Obstacle(points=[(0, 0), (9, 9)], floor="in", also=["ba"])
    s.obstacles.append(w)
    s.hidden = ["@in"]
    got = layers.visible(s, "")
    assert [(o.floor, o.also) for o in got.obstacles if o.id == w.id] == [("ba", [])] and w.floor == "in"
    assert any(o.id == w.id and o.floor == "in" for o in layers.visible(s, "in").obstacles)
    s.hidden = ["@/buildings"]
    assert not [o for o in layers.visible(s, "").obstacles if o.kind == "building"]

def test_keys_survive_saving_and_are_pruned():
    s = house()
    d = cam(s, 1, 1, "in")
    s.locked, s.hidden, s.order = [d.id, "@in/walls", "@in"], ["weg", "@nix", "@in/quatsch"], {"weg": 2, d.id: 1}
    t = Sheet.from_dict(s.to_dict())
    assert t.locked == [d.id, "@in/walls", "@in"] and t.hidden == [] and t.order == {d.id: 1}
    assert layers.is_locked(t, t.devices[0])
    t.remove({d.id})
    assert t.locked == ["@in/walls", "@in"] and t.order == {}

def test_buildings_can_have_a_name():
    s = house()
    s.obstacles[0].name = "Scheune"
    z = Zone(points=ring(150, 150, 300, 300))
    assert floors.buildings_in(s, z)[0][1] == "Scheune"
```

- [ ] **Schritt 2:** `python -m pytest tests/test_layers.py -q`, erwartet: Abbruch mit `ImportError: layers`
- [ ] **Schritt 3: Umsetzen.** `Sheet.order` nimmt nur ganze Zahlen an, andere Einträge fallen in `prune` weg. Ohne `name` heißt ein Gebäude weiter „Gebäude n“, die Zählung ändert sich nicht. `model.py` darf `layers` nur innerhalb von `prune` laden, sonst entsteht ein Ringimport.
- [ ] **Schritt 4:** gleicher Befehl, erwartet: 5 passed
- [ ] **Schritt 5:** `git add -A && git commit -m "Ebenen, Sperren und Ausblenden im Modell"`

### Task 2: In fester Reihenfolge zeichnen

**Files:**
- Modify: `buildwatch/ui/render.py` (`Options`, `paint_sheet`, `_layer`), `buildwatch/ui/report.py` (`shown_notes`, `sheet_image`, `Page.plan`), `buildwatch/ui/pages.py` (`plan`, `to_html`)
- Test: `tests/test_layers.py`

**Interfaces:**
- Consumes: `layers.visible`, `layers.stacked`
- Produces: `Options.hidden: bool = True` (Ausgeblendetes weglassen). `pages.py` setzt an beiden Stellen `hidden=False`.

- [ ] **Schritt 1: Tests schreiben** (Import `win`, `with_house` aus `test_ui`)

```python
def pixel(win, s, x, y, **opt):
    img = report.sheet_image(win.doc, s, render.Options(labels=False, gaps=False, **opt), 1000)
    return img.pixelColor(int(x), int(y)).getRgb()[:3]

def test_zone_is_drawn_above_the_building(win):
    s = with_house(win)
    before = pixel(win, s, 450, 400)
    s.zones.append(Zone(points=ring(400, 350, 100, 100), level=6))
    r, g, b = pixel(win, s, 400, 400)  # Rand der Zone
    assert (r, g, b) == (194, 43, 75) and pixel(win, s, 450, 400) != before

def test_hidden_is_left_out_of_pictures_but_not_of_documents(win):
    s = with_house(win)
    inside = pixel(win, s, 450, 400)
    s.hidden = ["@/buildings"]
    assert pixel(win, s, 450, 400) == (255, 255, 255)
    assert pixel(win, s, 450, 400, hidden=False) == inside

def test_hidden_camera_still_covers_its_zone(win):
    s = with_house(win)
    d = win.canvas.place_device("cam_bullet", 100, 400)
    s.zones.append(Zone(points=ring(150, 380, 60, 40), level=0))
    share = win.doc.analyse(s)[0].share
    s.hidden = [d.id]
    assert share > 0 and win.doc.analyse(s)[0].share == share
```

- [ ] **Schritt 2:** `python -m pytest tests/test_layers.py -q -k "drawn or hidden"`, erwartet: die drei neuen Tests schlagen fehl oder brechen an `hidden` ab
- [ ] **Schritt 3: Umsetzen.** `paint_sheet` arbeitet auf `layers.visible(sheet, opt.floor)`, wenn `opt.hidden` gilt. `_layer` zeichnet: Gebäude und freie Flächen, Zonen, Privatbereiche, Sichtbereiche, Lücken, Wände, Kabel, Geräte, Schilder, Texte, jeweils in der Folge von `stacked`. Bei Zonen zählen nur Ergebnisse von Geschossen, auf denen die sichtbare Kopie noch gilt. `Page.plan` und `shown_notes` nutzen für Legende, Gerätezahl und Zonentexte dieselbe sichtbare Kopie, `coverages` und `analyse` bekommen immer den ganzen Plan.
- [ ] **Schritt 4:** `python -m pytest -n4 -q`, erwartet: alles bestanden
- [ ] **Schritt 5:** `git commit -am "Ebenen in fester Reihenfolge zeichnen"`

### Task 3: Gezielt anklicken und verschieben

**Files:**
- Create: `buildwatch/ui/picking.py`
- Modify: `buildwatch/ui/canvas.py` (`_hit`, `_press_select`, `mouseReleaseEvent`, `mouseDoubleClickEvent`), `buildwatch/ui/window.py` (`_context`)
- Test: `tests/test_picking.py`

**Interfaces:**
- Consumes: `layers.visible`, `layers.stacked`, `layers.is_locked`
- Produces:
  - `picking.hits(sheet, floor: str, opt, how: str, x: float, y: float, u: float, locked: bool = False) -> list`, oberstes zuerst, als Originale aus `sheet`, nicht als Kopien. `how` ist die Art der Notizen, `locked=True` liefert nur Gesperrtes.
  - `picking.inside(e, x, y, u) -> bool`: die Stelle liegt in der Fläche und nicht am Rand
  - `picking.title(sheet, e) -> str`: Anzeigename, sonst Art („Wand“), bei Gebäuden der Name aus `buildings_in`-Zählung, bei Texten der Anfang des Texts
  - `Canvas.hits(pos, locked=False) -> list`, `Canvas._hit(pos)` ist weiter das erste oder `None`

Rang der Treffer: Geräte (nächstes zuerst), Notiznummern, Texte, Kabel, Ränder (7 Punkte Abstand wie bisher), Flächen von klein nach groß. `Sheet.order` geht innerhalb eines Rangs vor. Löcher in Wandflächen zählen nicht. Von anderen Geschossen sind wie bisher nur Geräte greifbar.

- [ ] **Schritt 1: Tests schreiben** (`click`, `drag`, `win`, `with_house` aus `test_ui`, `ring` aus `test_layers`)

```python
@pytest.fixture
def yard(win):
    s = with_house(win)  # Gebäude (300, 300) bis (600, 500)
    s.zones = [Zone(name="Tür", points=ring(400, 350, 80, 80)), Zone(name="Hof", points=ring(20, 20, 900, 700))]
    s.obstacles.append(Obstacle(kind="area", points=ring(50, 550, 100, 100), closed=True))
    win.doc.touch()
    return win, s

def test_the_smallest_area_wins(yard, qtbot):
    win, s = yard
    for at, want in (((440, 390), s.zones[0]), ((330, 330), s.obstacles[0]), ((100, 600), s.obstacles[1]), ((800, 100), s.zones[1])):
        click(qtbot, win, *at)
        assert win.doc.selected() == [want]

def test_clicking_again_goes_deeper(yard, qtbot):
    win, s = yard
    seen = []
    for _ in range(4):
        click(qtbot, win, 440, 390)
        seen.append(win.doc.selected()[0].id)
    assert seen == [s.zones[0].id, s.obstacles[0].id, s.zones[1].id, s.zones[0].id]

def test_double_click_does_not_go_deeper(yard, qtbot):
    win, s = yard
    d = win.canvas.place_device("nvr", 440, 390)
    win.doc.select([])
    click(qtbot, win, 440, 390, dbl=True)
    assert win.doc.selected() == [d]

def test_an_area_moves_only_when_selected(yard, qtbot):
    win, s = yard
    house, was = s.obstacles[0], list(s.obstacles[0].points)
    drag(qtbot, win, (320, 320), (380, 480))
    assert house.points == was
    click(qtbot, win, 330, 480)
    assert win.doc.selected() == [house]
    drag(qtbot, win, (330, 480), (350, 480))
    assert house.points[0][0] == pytest.approx(320, abs=3)

def test_locked_and_hidden_are_out_of_reach(yard):
    win, s = yard
    s.locked, s.hidden = ["@/buildings"], [s.zones[1].id]
    at = win.canvas.to_win(330, 330)
    assert win.canvas.hits(at) == [] and win.canvas.hits(at, locked=True) == [s.obstacles[0]]
```

- [ ] **Schritt 2:** `python -m pytest tests/test_picking.py -q`, erwartet: 5 failed
- [ ] **Schritt 3: Umsetzen.** Regeln für die Maus:
  - Drücken auf ein gewähltes Element der Trefferliste bereitet das Verschieben genau dieses Elements vor, auch wenn etwas darüber liegt.
  - Drücken in eine nicht gewählte Fläche (`inside`) beginnt den Auswahlrahmen. Loslassen ohne Bewegung wählt sie.
  - Loslassen ohne Bewegung, höchstens 4 Punkte neben dem letzten Klick: nächster Treffer nach dem gewählten, am Ende wieder der oberste. Sonst der oberste.
  - Umschalt und Strg schalten wie bisher den obersten Treffer um. Der zweite Klick eines Doppelklicks schaltet nie weiter.
- [ ] **Schritt 4: Kontextmenü.** Ab zwei Treffern „Hier auswählen“ mit `picking.title` je Treffer. Für jeden gesperrten Treffer „<Name> entsperren“, das den Schlüssel entfernt, der ihn sperrt. „In den Vordergrund“ setzt `order` auf Höchstwert der Ebene plus 1, „In den Hintergrund“ auf Tiefstwert minus 1.
- [ ] **Schritt 5:** `python -m pytest -n4 -q`, erwartet: alles bestanden
- [ ] **Schritt 6:** `git add -A && git commit -m "Elemente gezielt anklicken, Flächen nicht versehentlich verschieben"`

### Task 4: Sperren durchsetzen, Kürzel

**Files:**
- Modify: `buildwatch/ui/doc.py`, `buildwatch/ui/canvas.py` (`_handles`, Auswahlrahmen, Pfeiltasten, Verschieben), `buildwatch/ui/inspector.py` (`delete`, `_floor_choice`, `_spread`), `buildwatch/ui/window.py` (Menü Bearbeiten, Alles auswählen)
- Test: `tests/test_layers.py`

**Interfaces:**
- Produces, alles in `Doc`, jeweils ein Schritt für Rückgängig:
  - `free(items: list) -> list`: ohne Gesperrtes. Fällt etwas weg, meldet `told` „Gesperrt: <Namen>“
  - `set_locked(keys: list[str], on: bool) -> None`, `set_hidden(keys: list[str], on: bool) -> None`
  - `unlock_all() -> None`, `show_all() -> None` für den aktuellen Plan

Kürzel im Menü „Bearbeiten“: Strg+L sperren, Strg+Umschalt+L alles entsperren, Strg+H ausblenden, Strg+Umschalt+H alles einblenden, Strg+Bild auf und Strg+Bild ab für Vordergrund und Hintergrund. Bild auf und Bild ab wechselt im Plan das Geschoss, in `Canvas.keyPressEvent` und nicht als Menükürzel, sonst rollen Listen nicht mehr.

- [ ] **Schritt 1: Tests schreiben**

```python
def test_locked_elements_stay_put(win, qtbot):
    s = with_house(win)
    a, b = win.canvas.place_device("nvr", 100, 100), win.canvas.place_device("nvr", 200, 100)
    told = []
    win.doc.told.connect(told.append)
    win.doc.set_locked([a.id], True)
    win.doc.select([a.id, b.id])
    qtbot.keyClick(win.canvas, Qt.Key.Key_Right)
    assert a.x == 100 and b.x > 200
    win.delete()
    assert s.devices == [a] and a.name in told[-1]
    win.doc.undo()
    assert len(win.doc.sheet.devices) == 2

def test_select_all_skips_locked_and_hidden(win):
    s = with_house(win)
    a, b = win.canvas.place_device("nvr", 100, 100), win.canvas.place_device("nvr", 200, 100)
    win.doc.set_locked(["@/buildings"], True)
    win.doc.set_hidden([b.id], True)
    win.select_all()
    assert win.doc.selection == {a.id}
    win.doc.show_all()
    win.doc.unlock_all()
    win.select_all()
    assert len(win.doc.selection) == 3 and not s.hidden and not s.locked
```

- [ ] **Schritt 2:** `python -m pytest tests/test_layers.py -q -k "locked_elements or select_all"`, erwartet: 2 failed
- [ ] **Schritt 3: Umsetzen.** „Alles auswählen“ wird `MainWindow.select_all()`. Griffe erscheinen bei Gesperrtem nicht. Geschosswechsel und „Gilt auch für“ sind bei Gesperrtem abgeschaltet mit Hinweis „Gesperrt“. Ein Schrank mit Inhalt gilt beim Löschen als gesperrt, wenn er selbst gesperrt ist.
- [ ] **Schritt 4:** `python -m pytest -n4 -q`, erwartet: alles bestanden
- [ ] **Schritt 5:** `git commit -am "Gesperrte Elemente bleiben stehen, Kürzel für Sperren und Ausblenden"`

### Task 5: Baum „Ebenen“ ersetzt die Liste

**Files:**
- Create: `buildwatch/ui/layertree.py`
- Modify: `buildwatch/ui/window.py` (`_docks`, `_sync`, `_fill_table`, `_table_select`, `_selection`), `buildwatch/ui/icons.py` (`_tool`: `eye`, `eye_off`, `lock`, `unlock`), `buildwatch/ui/canvas.py` (`reveal`)
- Test: `tests/test_layertree.py`, `tests/test_racks.py` (`test_table_lists_contents_below_the_rack` auf den Baum umstellen)

**Interfaces:**
- Consumes: `layers.*`, `picking.title`, `Doc.set_hidden`, `Doc.set_locked`
- Produces:
  - `LayerTree(doc: Doc)` als `win.tree`, Signale `revealed(str)`, `note_opened(object)`
  - `LayerTree.sync() -> None`, `LayerTree.rows() -> list[tuple[int, str, str]]` (Tiefe, Text, Schlüssel) der sichtbaren Zeilen
  - `LayerTree.row(key: str) -> QTreeWidgetItem`, `LayerTree.toggle(key: str, what: str, everywhere: bool = False)` mit `what` gleich `"hidden"` oder `"locked"`
  - `Canvas.reveal(id_: str) -> None`: rückt den Plan nur, wenn das Element nicht im Fenster liegt

Aufbau: Geschosse oben das höchste (`floors.base`), „Außen“ bei Gleichstand unten. Darunter nur belegte Ebenen in der Folge von `LAYERS`, darin die Elemente nach Namen, Eingebautes unter seinem Schrank. Ohne weitere Geschosse entfällt die oberste Stufe. Spalten: Name (dehnbar), Angabe 92 (Kamera Reichweite, Zone Fläche, Kabel Länge, Gruppe Anzahl), Auge 28, Schloss 28. Was nur über das Menü „Ebenen“ aus ist, steht gedämpft mit Hinweis „Über „Ebenen“ in der Leiste ausgeblendet“.

- [ ] **Schritt 1: Tests schreiben**

```python
def test_tree_is_sorted_like_the_house(win):
    s = with_house(win)
    f = win.doc.add_floor("1. Etage", 3, True)
    d = win.canvas.place_device("cam_bullet", 400, 400)
    win.side.setCurrentWidget(win.tree)
    assert [(n, t) for n, t, _ in win.tree.rows()] == [
        (0, "1. Etage"), (1, "Kameras und Schilder"), (2, d.name), (0, "Außen"), (1, "Gebäude"), (2, "Gebäude 1")]

def test_eye_and_lock_work_on_every_step(win):
    s = with_house(win)
    f = win.doc.add_floor("1. Etage", 3, True)
    win.side.setCurrentWidget(win.tree)
    win.tree.toggle("@/buildings", "locked")
    win.tree.toggle("@" + f.id, "hidden")
    assert s.locked == ["@/buildings"] and s.hidden == ["@" + f.id]
    win.tree.toggle("@/buildings", "locked", everywhere=True)
    assert s.locked == []

def test_selection_goes_both_ways(win):
    s = with_house(win)
    d = win.canvas.place_device("cam_bullet", 100, 400)
    win.side.setCurrentWidget(win.tree)
    win.tree.row(s.obstacles[0].id).setSelected(True)
    assert s.obstacles[0].id in win.doc.selection
    win.doc.select([d.id])
    assert win.tree.row(d.id).isSelected() and not win.tree.row(s.obstacles[0].id).isSelected()
    assert win.side.currentWidget() is win.tree

def test_values_do_not_rebuild_or_shift_the_tree(win):
    s = with_house(win)
    d = win.canvas.place_device("cam_bullet", 100, 400)
    win.side.setCurrentWidget(win.tree)
    it, spots = win.tree.row(d.id), places(win)  # places, moved aus test_raster
    d.bearing = 200
    win.doc.touch()
    assert win.tree.row(d.id) is it and not moved(spots, places(win))
```

- [ ] **Schritt 2:** `python -m pytest tests/test_layertree.py -q`, erwartet: 4 failed
- [ ] **Schritt 3: Umsetzen.** Neu aufgebaut wird nur, wenn sich Geschosse, Elemente, Ebenen oder Namen ändern, sonst nur Angabe und Symbole. Anfangs ist alles aufgeklappt, nur Ebenen mit mehr als 12 Elementen sind zu. Danach merkt sich der Baum den Zustand je Schlüssel. Strg+Klick auf Auge oder Schloss einer Ebene ist `everywhere`: gleicher Zustand auf allen Geschossen des Plans. Ist ein Auge nur wegen der Stufe darüber aus, steht es gedämpft.
- [ ] **Schritt 4:** `python -m pytest -n4 -q`, erwartet: alles bestanden
- [ ] **Schritt 5:** `git add -A && git commit -m "Baum der Ebenen mit Auge und Schloss ersetzt die Liste"`

### Task 6: Im Baum arbeiten, Geschosse ordnen

**Files:**
- Modify: `buildwatch/ui/layertree.py`, `buildwatch/ui/doc.py` (`add_floor`, neu `move_floor`, `sort_floors`), `buildwatch/ui/floorbar.py` (`_context`), `buildwatch/ui/inspector.py` (`_obstacle`: Feld „Name“), `README.md`, `HELP` in `buildwatch/ui/window.py`
- Test: `tests/test_layertree.py`

**Interfaces:**
- Produces:
  - `Doc.move_floor(id_: str, step: int) -> None`, `Doc.sort_floors() -> None` (nach Fußboden aufsteigend). `Sheet.floors` ist die eine Reihenfolge für Leiste und PDF. `add_floor` fügt nach Höhe ein, spätere Höhenänderungen verschieben nichts von selbst.
  - `LayerTree.find(text: str) -> None`, `LayerTree.rename(key: str, name: str) -> None`, `LayerTree.drop(ids: list[str], floor: str) -> None`
  - `LayerTree.only(key: str) -> None`: alles andere im Plan ausblenden

- [ ] **Schritt 1: Tests schreiben**

```python
def test_floors_are_added_by_height_and_can_be_moved(win):
    with_house(win)
    roof, cellar, first = (win.doc.add_floor(n, h, True) for n, h in (("Dach", 6), ("Keller", -2.6), ("1. Etage", 3)))
    names = lambda: [f.name for f in win.doc.sheet.floors]
    assert names() == ["Keller", "1. Etage", "Dach"]
    win.doc.move_floor(roof.id, -1)
    assert names() == ["Keller", "Dach", "1. Etage"]
    win.doc.sort_floors()
    assert names() == ["Keller", "1. Etage", "Dach"]

def test_search_rename_drop_and_isolate(win):
    s = with_house(win)
    f = win.doc.add_floor("1. Etage", 3, True)
    win.doc.set_floor("")
    d = win.canvas.place_device("cam_bullet", 100, 400)
    win.side.setCurrentWidget(win.tree)
    win.tree.rename(s.obstacles[0].id, "Scheune")
    win.tree.find("scheu")
    assert [t for n, t, _ in win.tree.rows() if n == 2] == ["Scheune"]
    win.tree.find("")
    win.tree.drop([d.id], f.id)
    assert d.floor == f.id and win.doc.floor == f.id
    win.tree.only(d.id)
    shown = layers.visible(s, "")
    assert [e.id for e in shown.elements()] == [d.id]

def test_locked_and_built_in_devices_cannot_be_dropped(win):
    s = with_house(win)
    f = win.doc.add_floor("1. Etage", 3, True)
    win.doc.set_floor("")
    ns, sw = win.canvas.place_device("rack", 100, 100), win.canvas.place_device("switch", 700, 100)
    win.doc.put_in_rack([sw], ns)
    win.tree.drop([sw.id], f.id)
    assert sw.floor == "" and sw.rack == ns.id
    win.doc.set_locked([ns.id], True)
    win.tree.drop([ns.id], f.id)
    assert ns.floor == ""
```

- [ ] **Schritt 2:** `python -m pytest tests/test_layertree.py -q`, erwartet: 3 failed, 4 passed
- [ ] **Schritt 3: Umsetzen.** Doppelklick auf den Namen benennt um, bei Texten und Notizen öffnet er `edit_note`. Kontextmenü einer Zeile: Im Plan zeigen, Umbenennen, Nur dies zeigen, Sperren, Ausblenden, Auf Geschoss verschieben, Duplizieren, Löschen. Bei Geschossen in Baum und Leiste: Nach vorn, Nach hinten, Nach Höhe ordnen, Eigenschaften, Löschen. Knopf „Alles zeigen“ hebt Ausblenden und die Schalter im Menü „Ebenen“ auf und ist ohne Ausgeblendetes gesperrt.
- [ ] **Schritt 4: README und Hilfe.** README: Abschnitt zu `layers.py`, `picking.py`, `layertree.py` unter „Entwickeln“, „Rechts: Auswahl, Ebenen, Auswertung“ unter „Gestaltung“. `HELP`: Absatz „Ebenen“ mit Anklicken, Sperren, Ausblenden, Kürzeln.
- [ ] **Schritt 5:** `python -m pytest -n4 -q`, erwartet: alles bestanden. Danach Bildschirmfoto hell und dunkel mit Beispiel „Lagerhalle“ ansehen.
- [ ] **Schritt 6:** `git add -A && git commit -m "Im Ebenenbaum suchen, umbenennen und verschieben"`, Pull Request für Teil A

---

# Teil B: PDF-Ausgabe

### Task 7: Blattauswahl im Projekt

**Files:**
- Create: `buildwatch/plansets.py`
- Modify: `buildwatch/model.py` (`PrintSet`, `Project.prints`, `Sheet.views`)
- Test: `tests/test_plansets.py`

**Interfaces:**
- Produces:
  - `model.PrintSet(_Base)`: `pages: dict` (Zeile zu Liste der Planarten, fehlend `["all"]`), `paper: str = "A3"`, `orient: str = "auto"` (`auto|quer|hoch`), `ratio: int = 0` (0 = automatisch), `toc: bool = True`, `lists: list[str] = ["notes", "devices", "cables", "tech"]`, `ghost: bool = False`, `hidden: bool = False` (Ausgeblendetes mitdrucken), `out: str = "pdf"` (`pdf|pdfs|pngs`)
  - `Sheet.views(empty: bool = False)`: mit `empty=True` und Geschossen immer Übersicht, „Außen“ und jedes Geschoss. Ohne Argument wie bisher, das nutzen die Dokumente weiter.
  - `plansets.KINDS: dict[str, str]`: `all` Gesamtplan, `video` Kameraplan, `zones` Zonenplan, `cables` Kabelplan, `mount` Montageplan, `alarm` Einbruch, Brand, Zutritt
  - `plansets.PAPERS = ("A4", "A3", "A2", "A1", "A0")`, `plansets.RATIOS` (aus `report.py` hierher)
  - `plansets.row(sheet, floor: str | None) -> str`: `"<Plan-ID>/<Geschoss>"`, Übersicht `"<Plan-ID>/*"`
  - `plansets.Leaf(sheet, floor, kind)`, `plansets.leaves(project) -> list[Leaf]` in der Folge Plan, Geschoss, Planart
  - `plansets.filled(sheet, floor, kind) -> bool`: Es gibt dort etwas, das diese Planart zeigt. Gebäude allein zählen nicht.

- [ ] **Schritt 1: Tests schreiben**

```python
def test_every_floor_is_a_page_even_when_empty():
    s = house()
    p = Project(sheets=[s, Sheet(name="Hof")])
    assert [(x.sheet.name, x.floor, x.kind) for x in plansets.leaves(p)] == [
        ("Plan", None, "all"), ("Plan", "", "all"), ("Plan", "in", "all"), ("Plan", "ba", "all"), ("Hof", None, "all")]
    assert s.views() == [None]  # Dokumente wie bisher

def test_choice_is_saved_and_new_floors_join():
    s = house()
    p = Project(sheets=[s])
    p.prints.pages = {plansets.row(s, None): [], plansets.row(s, "in"): ["cables", "video"]}
    p = Project.from_dict(p.to_dict())
    p.sheets[0].floors.append(Floor("Dach", 6, False, "da"))
    assert [(x.floor, x.kind) for x in plansets.leaves(p)] == [("", "all"), ("in", "video"), ("in", "cables"), ("ba", "all"), ("da", "all")]

def test_nonsense_in_a_file_falls_back():
    d = Project(sheets=[house()]).to_dict()
    d["prints"] |= {"paper": "B7", "orient": "schief", "ratio": 77, "out": "doc", "lists": ["x", "tech"], "pages": {"a": "b", "weg/*": ["all"]}}
    q = Project.from_dict(d).prints
    assert (q.paper, q.orient, q.ratio, q.out, q.lists, q.pages) == ("A3", "auto", 0, "pdf", ["tech"], {})

def test_filled_knows_what_a_kind_shows():
    s = house()
    cam(s, 250, 250, "in")
    assert plansets.filled(s, "in", "video") and not plansets.filled(s, "in", "cables") and not plansets.filled(s, "", "all")
```

- [ ] **Schritt 2:** `python -m pytest tests/test_plansets.py -q`, erwartet: Abbruch mit `ImportError: plansets`
- [ ] **Schritt 3: Umsetzen.** `Project.from_dict` wandelt `prints` um wie `settings`. Zeilen gelöschter Pläne und Geschosse fallen beim Öffnen weg.
- [ ] **Schritt 4:** gleicher Befehl, erwartet: 4 passed
- [ ] **Schritt 5:** `git add -A && git commit -m "Blattauswahl für die PDF-Ausgabe im Projekt"`

### Task 8: PDF nach Auswahl schreiben

**Files:**
- Modify: `buildwatch/ui/report.py` (`Page`, `_Pdf`, `write_pdf`), `buildwatch/ui/render.py` (`Options.groups`, `_shown`), `buildwatch/ui/window.py` (`export_pdf`)
- Test: `tests/test_print.py`, dazu `tests/test_ui.py` (`test_exports`: jetzt 5 Seiten, der Plan steht auf der zweiten, `test_floors_in_pdf_and_lists`: `win.doc.project.prints.toc = False`)

**Interfaces:**
- Consumes: `plansets.leaves`, `PrintSet`
- Produces:
  - `Options.groups: frozenset | None = None`, nur Geräte dieser Gewerke
  - `report.kind_options(kind: str, opt: Options) -> Options`
  - `report.write_pdf(doc, path: str, opt, prints: PrintSet | None = None)`, ohne Angabe `doc.project.prints`. Der Parameter `size` entfällt.
  - `Page.plan(sheet, opt, floor=None, how=None, kind="all", ghost=False, ratio=0)`
  - `report.fit(sheet, paper: str, orient: str, ratio: int = 0) -> tuple[bool, float]`: quer ja oder nein, Punkte je Bildpixel. Mit festem Maßstab gewinnt bei `auto` die Lage mit weniger Teilen, bei Gleichstand quer.

| Planart | Gewerke | Sichtbereiche | Zonen, Lücken | Kabel |
|---|---|---|---|---|
| `all` | wie Bildschirm | wie Bildschirm | wie Bildschirm | wie Bildschirm |
| `video` | video | ja | nein | nein |
| `zones` | video | ja | ja | nein |
| `cables` | alle | nein | nein | ja |
| `mount` | alle | nein | nein | nein |
| `alarm` | intrusion, fire, access | ja | nein | nein |

Alle außer `all` zeigen Hindernisse und Beschriftungen immer, Notizen wie eingestellt.

- [ ] **Schritt 1: Tests schreiben**

```python
def read(path):
    pdf = pypdfium2.PdfDocument(str(path))
    out = [(round(p.get_width()), round(p.get_height()), p.get_textpage().get_text_range()) for p in pdf]
    pdf.close()
    return out

@pytest.fixture
def floors3(win):
    s = with_house(win)
    win.canvas.place_device("cam_bullet", 100, 400)
    win.doc.add_floor("1. Etage", 3, True)
    win.canvas.place_device("cam_bullet", 400, 400)
    win.doc.add_floor("Dach", 6, False)  # leer
    win.doc.project.prints.lists = []
    return win, s

def test_directory_and_one_page_per_floor(floors3, tmp_path):
    win, s = floors3
    report.write_pdf(win.doc, str(tmp_path / "a.pdf"), win.canvas.opt)
    got = read(tmp_path / "a.pdf")
    assert len(got) == 5 and "Blattverzeichnis" in got[0][2] and "Dach" in got[0][2]
    for page, name in zip(got[1:], ("alle Geschosse", "Außen", "1. Etage", "Dach")):
        assert name in page[2]
    assert "5 von 5" in got[4][2]

def test_kinds_get_their_own_sheet(floors3, tmp_path):
    win, s = floors3
    win.doc.project.prints.pages = {plansets.row(s, f): [] for f in s.views(True)} | {plansets.row(s, None): ["video", "cables"]}
    report.write_pdf(win.doc, str(tmp_path / "a.pdf"), win.canvas.opt)
    _, video, cables = read(tmp_path / "a.pdf")
    assert "Kameraplan" in video[2] and "Bildqualität" in video[2]
    assert "Kabelplan" in cables[2] and "Bildqualität" not in cables[2]

def test_paper_and_orientation(floors3, tmp_path):
    win, s = floors3
    pr = win.doc.project.prints
    pr.toc, pr.paper, pr.orient = False, "A4", "hoch"
    report.write_pdf(win.doc, str(tmp_path / "a.pdf"), win.canvas.opt)
    assert {(w, h) for w, h, _ in read(tmp_path / "a.pdf")} == {(595, 842)}
    s.width, s.height = 400, 2000
    assert not report.fit(s, "A3", "auto")[0]
    s.width, s.height = 2000, 400
    assert report.fit(s, "A3", "auto")[0]

def test_nothing_chosen_writes_no_file(floors3, tmp_path):
    win, s = floors3
    win.doc.project.prints.pages = {plansets.row(s, f): [] for f in s.views(True)}
    with pytest.raises(OSError):
        report.write_pdf(win.doc, str(tmp_path / "a.pdf"), win.canvas.opt)
    assert not (tmp_path / "a.pdf").exists()

def test_fixed_ratio_without_scale_is_fitted(floors3, tmp_path):
    win, s = floors3
    s.m_per_px = None
    win.doc.project.prints.ratio = 50
    report.write_pdf(win.doc, str(tmp_path / "a.pdf"), win.canvas.opt)
    assert len(read(tmp_path / "a.pdf")) == 5
```

- [ ] **Schritt 2:** `python -m pytest tests/test_print.py -q`, erwartet: 5 failed
- [ ] **Schritt 3: Umsetzen.**
  - Papier und Lage vor `newPage()` setzen und danach `Page.W` und `Page.H` neu lesen. Listen und Verzeichnis stehen im gewählten Papier, quer.
  - Plankopf: Kopfzeile „Plan“ wird zur Planart („Kabelplan, Stand A“), Blatt „2 von 5, 1:100“. Die Gesamtzahl steht erst nach den Listen fest: Dokument einmal auf einen Puffer zeichnen und zählen, dann schreiben.
  - Blattverzeichnis: Tabelle Blatt, Plan, Geschoss, Planart, Maßstab, darunter Projekt, Kunde, Adresse, Stand. Nur ab zwei Planblättern, als Blatt 1.
  - `ghost` zeichnet auf Geschossblättern die anderen blass mit. `PrintSet.hidden` setzt `Options.hidden=False`.
  - Bildqualität in der Randspalte nur, wenn die Planart Sichtbereiche zeigt. Beim Kabelplan stehen dort stattdessen die Kabel des Blatts mit Länge.
- [ ] **Schritt 4:** `python -m pytest -n4 -q`, erwartet: alles bestanden
- [ ] **Schritt 5:** `git add -A && git commit -m "PDF mit einem Blatt je Geschoss und Planart"`

### Task 9: Fester Maßstab über mehrere Blätter

**Files:**
- Modify: `buildwatch/plansets.py`, `buildwatch/ui/report.py`
- Test: `tests/test_plansets.py`, `tests/test_print.py`

**Interfaces:**
- Produces:
  - `plansets.tiles(w: float, h: float, room_w: float, room_h: float, overlap: float = 28.35) -> list[tuple[str, float, float]]`: Name und linke obere Ecke im Plan in Punkten. Name aus Zeile als Buchstabe und Spalte als Zahl. Passt alles, genau `[("", 0.0, 0.0)]`.
  - `Page.plan(..., tile: tuple[str, float, float] | None = None)`
  - `plansets.LIMIT = 60` Teile je Planblatt, darüber wirft `write_pdf` `OSError("Der Maßstab ergibt mehr als 60 Teile je Planblatt.")`

- [ ] **Schritt 1: Tests schreiben**

```python
def test_tiles_cover_the_plan_and_overlap():
    assert plansets.tiles(500, 300, 500, 300) == [("", 0.0, 0.0)]
    got = plansets.tiles(900, 300, 500, 300, 20)
    assert [n for n, *_ in got] == ["A1", "A2"] and got[1][1] == 480
    got = plansets.tiles(1400, 1400, 500, 500, 50)
    assert len(got) == 9 and got[-1][0] == "C3"
    for axis in (1, 2):
        spots = sorted({t[axis] for t in got})
        assert spots[0] == 0 and spots[-1] + 500 >= 1400 and all(b - a <= 450 for a, b in zip(spots, spots[1:]))

def test_fixed_ratio_prints_in_parts(floors3, tmp_path):
    win, s = floors3  # 50 x 40 m
    pr = win.doc.project.prints
    pr.toc, pr.ratio, pr.paper = False, 50, "A3"
    pr.pages = {plansets.row(s, f): [] for f in s.views(True)} | {plansets.row(s, ""): ["all"]}
    report.write_pdf(win.doc, str(tmp_path / "a.pdf"), win.canvas.opt)
    got = read(tmp_path / "a.pdf")
    assert len(got) > 1 and all("1:50" in t for *_, t in got) and "Teil A1" in got[0][2]
    pr.ratio = 10
    with pytest.raises(OSError, match="60 Teile"):
        report.write_pdf(win.doc, str(tmp_path / "b.pdf"), win.canvas.opt)
```

- [ ] **Schritt 2:** `python -m pytest tests/test_plansets.py tests/test_print.py -q -k "tiles or parts"`, erwartet: 2 failed
- [ ] **Schritt 3: Umsetzen.** Auf jedem Teil oben rechts im Planfeld eine kleine Übersicht aller Teile, der eigene hervorgehoben, und Schnittmarken an den Überlappungen. Im Blattverzeichnis steht ein zerteilter Plan einmal mit Blattbereich („3 bis 8“).
- [ ] **Schritt 4:** gleicher Befehl, erwartet: 2 passed
- [ ] **Schritt 5:** `git commit -am "Fester Maßstab verteilt große Pläne auf mehrere Blätter"`

### Task 10: Fenster „Ausgeben“

**Files:**
- Create: `buildwatch/ui/printdialog.py`
- Modify: `buildwatch/ui/window.py` (`export_pdf`)
- Test: `tests/test_printdialog.py`

**Interfaces:**
- Consumes: `plansets.*`, `report.Page`, `report.fit`, `notes.MODES`
- Produces:
  - `PrintDialog(parent, doc: Doc, opt: Options)`, nach `exec()` steht die Auswahl in `doc.project.prints`, bei Abbruch bleibt der alte Stand
  - `PrintDialog.checks: dict[tuple[str, str], QCheckBox]` (Zeile, Planart), `PrintDialog.count: Slot`, `PrintDialog.ok: QPushButton`
  - `PrintDialog.pick(which: str)` mit `"all"`, `"none"`, `"filled"`

Aufbau: links die Blatttabelle mit klickbaren Zeilen- und Spaltenköpfen (schaltet alle darin) und Knöpfen „Alle Geschosse“, „Keine“, „Alles mit Inhalt“. Leere Felder sind gedämpft und bleiben wählbar, Hinweis „leer“. Rechts Vorschau des angeklickten Blatts, darunter Papier, Lage, Maßstab, Notizen, Beilagen, „Andere Geschosse blass“, „Ausgeblendetes mitdrucken“, Ausgabe. Unten die Zählung „7 Blätter: 5 Pläne, Blattverzeichnis, Listen“.

- [ ] **Schritt 1: Tests schreiben**

```python
@pytest.fixture
def dlg(floors3, qtbot):  # floors3 aus test_print
    win, s = floors3
    d = PrintDialog(win, win.doc, win.canvas.opt)
    qtbot.addWidget(d)
    return win, s, d

def test_all_floors_are_offered_and_checked(dlg):
    win, s, d = dlg
    assert [k for k, w in d.checks.items() if w.isChecked()] == [(plansets.row(s, f), "all") for f in s.views(True)]
    d.pick("none")
    assert not d.ok.isEnabled()
    d.pick("filled")
    on = {k for k, w in d.checks.items() if w.isChecked()}
    assert (plansets.row(s, s.floors[0].id), "video") in on and not any(r == plansets.row(s, s.floors[1].id) for r, _ in on)

def test_cancel_keeps_and_accept_saves(dlg):
    win, s, d = dlg
    was = win.doc.project.prints.to_dict()
    d.pick("none")
    d.reject()
    assert win.doc.project.prints.to_dict() == was
    d = PrintDialog(win, win.doc, win.canvas.opt)
    d.checks[plansets.row(s, None), "all"].setChecked(False)
    d.accept()
    assert [x.floor for x in plansets.leaves(win.doc.project)] == ["", s.floors[0].id, s.floors[1].id]

def test_choices_do_not_shift_the_window(dlg):
    win, s, d = dlg
    d.show()
    spots = places(d)
    for which in ("none", "filled", "all"):
        d.pick(which)
        assert not moved(spots, places(d))
```

- [ ] **Schritt 2:** `python -m pytest tests/test_printdialog.py -q`, erwartet: Abbruch mit `ImportError: printdialog`
- [ ] **Schritt 3: Umsetzen.** Strg+P und „PDF ausgeben“ öffnen das Fenster. Es ersetzt für die PDF die Rückfrage `ask_notes`, für „Plan als Bild“ bleibt sie. Die Vorschau zeichnet verzögert (150 ms nach der letzten Änderung) mit `report.Page` auf ein Bild. Das Fenster passt auf 1280 × 720.
- [ ] **Schritt 4:** `python -m pytest -n4 -q`, erwartet: alles bestanden
- [ ] **Schritt 5:** `git add -A && git commit -m "Fenster für die PDF-Ausgabe mit Blattauswahl und Vorschau"`

### Task 11: Je Blatt eine Datei, Abschluss

**Files:**
- Modify: `buildwatch/ui/report.py`, `buildwatch/ui/window.py` (`export_pdf`, `HELP`), `README.md`
- Test: `tests/test_print.py`

**Interfaces:**
- Produces: `report.names(project, ext: str) -> list[str]`, `report.write_each(doc, folder: str, opt) -> list[Path]` für `out` gleich `pdfs` oder `pngs`

Dateiname: `<Projekt> 03 <Plan>, <Geschoss>, <Planart>.pdf`, Gesamtplan ohne Planart, Teile mit `Teil A1`. Nicht erlaubte Zeichen `/\:*?"<>|` werden `-`, höchstens 120 Zeichen vor der Endung. PNG mit 200 dpi samt Plankopf, ohne Listen und Verzeichnis.

- [ ] **Schritt 1: Tests schreiben**

```python
def test_one_file_per_sheet(floors3, tmp_path):
    win, s = floors3
    s.floors[0].name = s.floors[1].name = "EG/Halle"
    for out, ext in (("pdfs", ".pdf"), ("pngs", ".png")):
        win.doc.project.prints.out = out
        got = report.write_each(win.doc, str(tmp_path), win.canvas.opt)
        assert len({p.name.lower() for p in got}) == 4 and all(p.suffix == ext and p.stat().st_size > 1000 for p in got)
        assert any("EG-Halle" in p.name for p in got)

def test_existing_files_are_not_replaced_unasked(floors3, tmp_path, monkeypatch):
    win, s = floors3
    win.doc.project.prints.out = "pdfs"
    first = tmp_path / report.names(win.doc.project, ".pdf")[0]
    first.write_text("alt")
    monkeypatch.setattr(QFileDialog, "getExistingDirectory", lambda *a, **k: str(tmp_path))
    monkeypatch.setattr(PrintDialog, "exec", lambda self: 1)
    monkeypatch.setattr(QMessageBox, "question", lambda *a, **k: QMessageBox.StandardButton.No)
    win.export_pdf()
    assert first.read_text() == "alt" and len(list(tmp_path.glob("*.pdf"))) == 1
```

- [ ] **Schritt 2:** `python -m pytest tests/test_print.py -q -k "file"`, erwartet: die beiden neuen Tests schlagen fehl
- [ ] **Schritt 3: Umsetzen.** Bei `pdfs` und `pngs` fragt `export_pdf` nach einem Ordner statt nach einer Datei. Gibt es Dateien schon, einmal für alle fragen. Schlägt ein Blatt fehl, bleiben fertige liegen, die Meldung nennt das betroffene.
- [ ] **Schritt 4: README und Hilfe.** README, „Ablauf“ Punkt 7 und „Entwickeln“ (`plansets.py`, `printdialog.py`, neue Planarten in `KINDS` und `kind_options`). `HELP`: Absatz „PDF ausgeben“.
- [ ] **Schritt 5:** `python -m pytest -n4 -q`, erwartet: alles bestanden
- [ ] **Schritt 6: In der echten Laufzeit prüfen.** `PYTHON=python3.13 flatpak/build.sh`, installieren, `flatpak/pruefen.sh`. „Beispiel Lagerhalle“ öffnen, zwei Geschosse anlegen, als eine PDF und je Blatt ausgeben, alle Seiten ansehen.
- [ ] **Schritt 7:** `git add -A && git commit -m "Pläne je Blatt als eigene Datei ausgeben"`, Pull Request für Teil B
