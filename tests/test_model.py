import zipfile
import pytest
from buildwatch import catalog, store
from buildwatch.model import Cable, Obstacle, Project, Sheet, Zone


def sample():
    s = Sheet(name="EG", image=b"\x89PNG-inhalt", image_ext="png", width=800, height=600, m_per_px=0.02)
    cam = catalog.create("cam_bullet", 100, 120)
    cam.name = "K01"
    s.devices.append(cam)
    s.obstacles.append(Obstacle(kind="wall", points=[(0, 0), (10, 10)]))
    s.zones.append(Zone(name="Einfahrt", points=[(0, 0), (9, 0), (9, 9)]))
    s.cables.append(Cable(points=[(0, 0), (5, 5)]))
    return Project(name="Haus Ä", sheets=[s])


def test_roundtrip_keeps_everything(tmp_path):
    p = sample()
    f = tmp_path / "a.buildwatch"
    store.save(p, f)
    q = store.load(f)
    assert q.to_dict() == p.to_dict()
    assert q.sheets[0].image == b"\x89PNG-inhalt"


@pytest.mark.parametrize("cut", [0, 50])
def test_broken_file_is_reported(tmp_path, cut):
    f = tmp_path / "a.buildwatch"
    store.save(sample(), f)
    f.write_bytes(f.read_bytes()[:cut])
    with pytest.raises(store.StoreError):
        store.load(f)


def test_foreign_zip_is_reported(tmp_path):
    f = tmp_path / "x.buildwatch"
    with zipfile.ZipFile(f, "w") as z:
        z.writestr("foo", "bar")
    with pytest.raises(store.StoreError):
        store.load(f)


def test_newer_format_is_refused(tmp_path):
    p = sample()
    f = tmp_path / "x.buildwatch"
    store.save(p, f, _version=99)
    with pytest.raises(store.StoreError, match="neueren"):
        store.load(f)


def test_unknown_fields_and_types_do_not_break_loading():
    d = sample().to_dict()
    d["sheets"][0]["devices"][0]["zukunft"] = 1
    d["sheets"][0]["devices"][0]["type"] = "gibtsnicht"
    p = Project.from_dict(d)
    assert catalog.get(p.sheets[0].devices[0].type).label


def test_failed_save_keeps_old_file(tmp_path, monkeypatch):
    f = tmp_path / "a.buildwatch"
    store.save(sample(), f)
    old = f.read_bytes()
    bad = sample()
    bad.sheets[0].image = None
    monkeypatch.setattr(store.json, "dumps", lambda *a, **k: 1 / 0)
    with pytest.raises(ZeroDivisionError):
        store.save(bad, f)
    assert f.read_bytes() == old


def test_next_name_fills_from_existing():
    p = sample()
    assert catalog.next_name(p, "cam_dome") == "K02"
    assert catalog.next_name(p, "pir") == "BM01"
