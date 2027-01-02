import json

import pytest

from buildwatch import calc, catalog, coverage, products
from buildwatch.docs import auto, engine, forms
from buildwatch.docs.engine import Book, Context, Table, Text, Title
from buildwatch.model import Cable, Photo, Project, Revision, Sheet, Zone


def sample(filled=True):
    p = Project(name="Halle 7", customer="Muster GmbH", address="Hafenstraße 1", sheets=[Sheet(name="Hof", width=1000, height=800, m_per_px=0.05)])
    s = p.sheets[0]
    sw = catalog.create("switch", 500, 700)
    sw.name = "SW01"
    rec = catalog.create("nvr", 520, 700)
    rec.name = "NVR01"
    s.devices += [sw, rec]
    for i in (1, 2):
        d = products.create(products.find("Axis P3288-LVE"), 100 * i, 100)
        d.name = f"K0{i}"
        if filled:
            d.purpose, d.area, d.goal, d.goal_dist = "Schutz vor Einbruch", f"Tor {i}", 125.0, 6.0
            d.interest, d.mount, d.light, d.switch, d.recorder, d.port = "Einbruch im Mai", "Fassade, Beton", "Straßenlaterne", sw.id, rec.id, i
        s.devices.append(d)
    s.zones += [Zone(name="Vorfeld", points=[(100, 200), (300, 200), (300, 300)]), Zone(kind="private", name="Nachbar", points=[(0, 700), (90, 700), (90, 790)])]
    s.cables.append(Cable(name="N01", points=[(100, 100), (500, 700)], start=s.devices[2].id, end=sw.id))
    return p


def book(p):
    cov = lambda s: {d.id: coverage.compute(s, d, p.settings) for d in s.devices}
    return Book(p, cov, lambda s: coverage.analyse_zones(s, cov(s), p.settings))


def text(blocks):
    return json.dumps([b.__dict__ for b in blocks if not isinstance(b, engine.Plan)], default=str, ensure_ascii=False)


def field(doc, key):
    return next(f for s in forms.BY_KEY[doc].sections for f in s.fields if f.key == key)


def test_definitions_are_consistent():
    shared = {}
    for d in forms.DOCUMENTS:
        keys = [s.key for s in d.sections]
        assert len(keys) == len(set(keys)), d.key
        for s in d.sections:
            for f in s.fields:
                if f.kind == "auto":
                    assert f.key.removeprefix("auto.") in auto._BLOCKS
                elif f.key.startswith("@"):
                    assert hasattr(Project(), f.key[1:])
                old = shared.setdefault(f.key, f)
                assert (old.kind, old.options, old.default) == (f.kind, f.options, f.default), f.key
                if d.multi and f.kind != "auto":
                    assert f.key.startswith("w.")


@pytest.mark.parametrize("p", [Project(), sample(False), sample()], ids=["leer", "ohne Angaben", "ausgefüllt"])
@pytest.mark.parametrize("empty", [False, True])
def test_every_document_builds(p, empty):
    b = book(p)
    for d in forms.DOCUMENTS:
        run = b.add_run(d) if d.multi else ""
        assert isinstance(b.blocks(d, Context(run=run, empty=empty))[0], Title)
        b.missing(d, run)
    engine.bundle(b, empty=empty)


def test_must_stays_with_a_line_and_optional_disappears():
    b = book(sample())
    d = forms.BY_KEY["uebergabe"]
    t = text(b.blocks(d))
    assert "Instandhaltungsvertrag" in t and "Beginn der Gewährleistung" not in t
    assert "Vorbehalte" not in t
    b.set(field("uebergabe", "uebergabe.abnahme"), "Abgenommen unter Vorbehalt")
    b.set(field("uebergabe", "uebergabe.gewaehr"), "2027-01-15")
    t = text(b.blocks(d))
    assert "Vorbehalte" in t and "15.01.2027" in t
    assert "Beginn der Gewährleistung" in text(book(sample()).blocks(d, Context(empty=True)))


def test_hiding_works_for_optional_only():
    b = book(sample())
    d = forms.BY_KEY["system"]
    for k in ("geraete", "strom", "kabel", "material"):
        b.set_hidden(d, k, True)
    t = text(b.blocks(d))
    assert "Geräte" in t and "Kabelliste" not in t and "N01" not in t and "Artikel" not in t
    u = forms.BY_KEY["uebergabe"]
    b.set_hidden(u, "uebergabe.vertrag", True)
    assert "Instandhaltungsvertrag" in text(b.blocks(u))


def test_bundle_never_repeats_an_entry():
    p = sample()
    b = book(p)
    b.set(field("projektdaten", "betreiber.anschrift"), "Einmalige Anschrift 5")
    b.set(field("projektdaten", "errichter.firma"), "Einmalfirma")
    b.set(field("abwaegung", "ds.betroffene"), ["Lieferanten"])
    parts = engine.bundle(b)
    everything = "".join(text(x) for _, _, x in parts)
    for once in ("Einmalige Anschrift 5", "Einmalfirma", "Lieferanten", "Einbruch im Mai\"], [\"K02", "Fassade, Beton\", \"3 m", "Tor 1\", \"Schutz"):
        assert everything.count(once) <= 1, once
    assert everything.count("Einmalige Anschrift 5") == 1
    assert "Siehe Projektdaten, Abschnitt „Betreiber“." in everything
    single = text(b.blocks(forms.BY_KEY["verzeichnis"]))
    assert "Einmalige Anschrift 5" in single and "Lieferanten" in single and "Schutz vor Einbruch" in single
    keys = [d.key for d, _, _ in parts]
    assert not {"schild", "infoblatt", "kalkulation", "montage", "anlagenbeschreibung"} & set(keys)


def test_tables_in_the_bundle_are_unique():
    parts = engine.bundle(book(sample()))
    seen = {}
    for d, _, blocks in parts:
        for t in blocks:
            if isinstance(t, Table) and len(t.rows) > 1 and any(any(c for c in r[1:]) for r in t.rows):
                key = json.dumps(t.rows)
                assert key not in seen, (d.key, seen.get(key))
                seen[key] = d.key


def test_missing_lists_camera_and_clears():
    p = sample(False)
    b = book(p)
    got = b.missing(forms.BY_KEY["anforderungen"])
    assert any("K01: Zweck fehlt" == m.text and m.device for m in got)
    assert not book(sample()).missing(forms.BY_KEY["anforderungen"])


def test_own_fields_sections_order_and_template():
    p = sample()
    b = book(p)
    d = forms.BY_KEY["uebergabe"]
    k = b.add_field(d, "abnahme", "Schlüsselnummer", "text", True)
    sec = b.add_section(d, "Sonderpunkte")
    k2 = b.add_field(d, sec, "Garten geprüft", "choice", False)
    b.move(d, sec, -10)
    assert [s.key for s in b.sections(d)][0] == sec
    assert any(m.field == k for m in b.missing(d))
    f = next(f for s in b.sections(d) for f in s.fields if f.key == k2)
    b.set(f, "Ja")
    t = text(b.blocks(d))
    assert t.index("Garten geprüft") < t.index("Schlüsselnummer")
    other = book(sample())
    other.use_template(json.loads(json.dumps(b.layout_template())))
    assert [s.key for s in other.sections(d)][0] == sec and "Garten geprüft" not in text(other.blocks(d))
    b.remove_own(d, sec)
    assert "Garten geprüft" not in text(b.blocks(d))


def test_test_results_survive_plan_changes_and_optional_can_go():
    p = sample()
    b = book(p)
    d = forms.BY_KEY["pruefung"]
    cam = next(x for x in p.devices() if x.name == "K02")
    b.values["pruefung.punkte"] = {f"{cam.id}.bild": {"r": "ok", "w": "passt", "n": ""}}
    before = b.missing(d)
    p.sheets[0].devices.remove(next(x for x in p.devices() if x.name == "K01"))
    t = text(b.blocks(d))
    assert "passt" in t and "In Ordnung" in t and "K01" not in t.replace("K01)", "")
    assert len(before) == len(b.missing(d))
    b.set_hidden(d, "sitz", True)
    b.set_hidden(d, "bild", True)
    t = text(b.blocks(d))
    assert "Befestigung" not in t and "Bildausschnitt" in t


def test_microphone_and_masks_create_tests():
    p = sample()
    d = next(x for x in p.devices() if x.name == "K01")
    d.product = "Axis Q1656"  # mit Mikrofon laut Datenblatt
    assert any(t.id == f"{d.id}.ton" for t in auto.tests(book(p)))
    d.product = "Axis Q1728 13 mm"
    assert not any(t.id == f"{d.id}.ton" for t in auto.tests(book(p)))


def test_service_runs_are_separate():
    b = book(sample())
    d = forms.BY_KEY["wartung"]
    one, two = b.add_run(d), b.add_run(d)
    f = field("wartung", "w.techniker")
    b.set(f, "Eins", one)
    b.set(f, "Zwei", two)
    assert (b.get(f, one), b.get(f, two)) == ("Eins", "Zwei")
    parts = [text(x) for k, _, x in engine.bundle(b) if k.key == "wartung"]
    assert len(parts) == 2 and "Eins" in parts[0] and "Eins" not in parts[1]
    b.remove_run(d, one)
    assert not any(k.startswith(one) for k in b.values)


@pytest.mark.parametrize("yes,need", [((), False), (("neu",), False), (("neu", "umfang"), True), (("oeffentlich",), True)])
def test_impact_assessment(yes, need):
    b = book(sample())
    b.values["ds.dsfa"] = {k: {"r": "ja" if k in yes else "nein"} for k, _ in forms.DSFA}
    assert auto.dsfa_result(b)[0] is need
    b.values["ds.dsfa"].pop("schutz")
    if not need:
        assert auto.dsfa_result(b)[0] is None


def test_sign_shows_the_longest_retention():
    p = sample()
    next(d for d in p.devices() if d.name == "K02").retention_days = 10.0
    t = text(book(p).blocks(forms.BY_KEY["schild"]))
    assert "Höchstens 10 Tage" in t
    p.settings.retention_days = 2
    assert "48 Stunden" in text(book(p).blocks(forms.BY_KEY["verzeichnis"]))


def test_costs():
    p = sample()
    for d in p.devices():
        d.price = 100.0
    b = book(p)
    b.values["intern.arbeit"] = [{"was": "Montage", "menge": "10", "einheit": "h", "preis": "60,50"}]
    b.values["intern.aufschlag"] = "10"
    t = text(b.blocks(forms.BY_KEY["kalkulation"]))
    assert "1.045,00 €" in t and "1.243,55 €" in t
    assert t.count("Umsatzsteuer") == 1 and t.count("Aufschlag") == 1
    assert auto.parse("1.234,5") == 1234.5 and auto.parse("abc") == 0 and auto.parse("nan") == 0


def test_prices_never_reach_customer_documents():
    p = sample()
    for d in p.devices():
        d.price = 4321.0
    t = "".join(text(x) for _, _, x in engine.bundle(book(p)))
    assert "4321" not in t and "4.321" not in t


def test_foreign_values_do_not_break_the_documents():
    p = sample()
    p.docs = {"werte": {"konzept.risiken": "x", "ds.tom": 3, "system.it": [], "pruefung.punkte": {"a": 1}, "ds.dsfa": {"neu": 1}, "betrieb.zeiten": 5,
                        "uebergabe.teilnehmer": [1, {"name": 2}]},
              "aufbau": {"uebergabe": {"aus": 3, "felder": {"abnahme": [{"x": 1}]}, "eigene": [1]}, "system": []}, "termine": {"wartung": "x"}, "gesamt": 7}
    b = book(p)
    for d in forms.DOCUMENTS:
        b.blocks(d)
        b.missing(d)
    engine.bundle(b)


def test_photos_and_revisions():
    p = sample()
    cam = next(d for d in p.devices() if d.name == "K01")
    p.photos += [Photo(device=cam.id, kind="tag", image=b"1"), Photo(caption="Technikraum", image=b"2")]
    p.revisions.append(Revision("B", "02.01.2027", "Kamera versetzt", "T"))
    b = book(p)
    card = next(x for x in b.blocks(forms.BY_KEY["system"]) if type(x).__name__ == "Card")
    assert card.images == [(b"1", "Referenzbild Tag")]
    assert "Technikraum" in text(b.blocks(forms.BY_KEY["begehung"])) and "Kamera versetzt" in text(b.blocks(forms.BY_KEY["projektdaten"]))
