"""Stellt aus Planung, Angaben und Aufbau die Inhalte der Dokumente zusammen. Ohne Oberfläche."""
from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field

from ..model import Project, new_id
from .forms import BY_KEY, DOCUMENTS, Document, F, Section

PROFILE = ("errichter.",)  # Angaben, die für neue Projekte vorbelegt werden


# --- Bausteine der Ausgabe ---
@dataclass
class Title:
    text: str
    sub: str = ""


@dataclass
class Heading:
    text: str
    level: int = 1


@dataclass
class Text:
    text: str
    muted: bool = False


@dataclass
class Pairs:
    rows: list[tuple[str, str]]  # leerer Wert: Schreiblinie


@dataclass
class Table:
    head: list[str]
    rows: list[list[str]]
    widths: list[float]
    groups: dict[int, str] = field(default_factory=dict)  # Zwischenzeile vor Zeile i
    right: tuple[int, ...] = ()
    total: bool = False  # letzte Zeile hervorheben


@dataclass
class Images:
    items: list[tuple[bytes, str]]


@dataclass
class Plan:
    sheet: object
    floor: str | None = None  # None = alle Geschosse


@dataclass
class Sign:
    roles: tuple[str, ...]


@dataclass
class Card:
    """Kamerablatt: zusammenhängend, wird nicht über Seiten getrennt."""
    title: str
    sub: str
    rows: list[tuple[str, str]]
    images: list[tuple[bytes, str]]


@dataclass
class Missing:
    section: str
    field: str
    text: str
    device: str = ""


BOX = {"": "", "ja": "Ja", "nein": "Nein", "na": "Entfällt"}


class Book:
    """Angaben und Aufbau eines Projekts. Liest und schreibt project.docs."""

    def __init__(self, project: Project, coverages: Callable | None = None, zones: Callable | None = None):
        self.p = project
        self.coverages = coverages or (lambda sheet: {})
        self.zones = zones or (lambda sheet: [])
        d = project.docs
        for k in ("werte", "aufbau", "termine"):
            if not isinstance(d.get(k), dict):
                d[k] = {}

    # --- Angaben ---
    @property
    def values(self) -> dict:
        return self.p.docs["werte"]

    def _key(self, f_key: str, run: str) -> str:
        return f"{run}/{f_key}" if run and f_key.startswith("w.") else f_key

    def get(self, f: F, run: str = ""):
        if f.key.startswith("@"):
            return getattr(self.p, f.key[1:])
        v = self.values.get(self._key(f.key, run))
        if v is None:
            v = f.default
        want = {"table": list, "multi": list, "checks": dict}.get(f.kind, str)
        if not isinstance(v, want):  # fehlt oder stammt aus einer fremden Datei
            v = want()
        if want is list:
            v = [x for x in v if isinstance(x, dict if f.kind == "table" else str)]
        return v

    def set(self, f: F, value, run: str = "") -> None:
        if f.key.startswith("@"):
            setattr(self.p, f.key[1:], value)
        else:
            self.values[self._key(f.key, run)] = value

    def raw(self, key: str, default=None):
        """Wert eines Feldes, das zu einem anderen Dokument gehört, samt Vorgabe."""
        for d in DOCUMENTS:
            for s in d.sections:
                for f in s.fields:
                    if f.key == key:
                        return self.get(f)
        return self.values.get(key, default)

    def flat(self, run: str = "") -> dict:
        """Werte für die Bedingungen `when`."""
        out = {f.key: f.default for d in DOCUMENTS for s in d.sections for f in s.fields if f.default is not None}
        out.update(self.values)
        if run:
            out.update({k.split("/", 1)[1]: v for k, v in self.values.items() if k.startswith(run + "/")})
        return out

    # --- Aufbau ---
    def layout(self, doc: str) -> dict:
        a = self.p.docs["aufbau"].get(doc)
        if not isinstance(a, dict):
            a = {}
        for k, t in (("aus", list), ("folge", list), ("eigene", list), ("felder", dict), ("titel", dict)):
            if not isinstance(a.get(k), t):
                a[k] = t()
        for k in ("vor", "nach"):
            if not isinstance(a.get(k), str):
                a[k] = ""
        a["eigene"] = [x for x in a["eigene"] if isinstance(x, dict) and {"key", "title"} <= x.keys()]
        a["felder"] = {k: [x for x in v if isinstance(x, dict) and {"key", "label", "kind"} <= x.keys()]
                       for k, v in a["felder"].items() if isinstance(v, list)}
        self.p.docs["aufbau"][doc] = a
        return a

    def sections(self, doc: Document) -> list[Section]:
        """Abschnitte in eingestellter Reihenfolge, mit eigenen Abschnitten und Feldern."""
        a = self.layout(doc.key)
        extra = {k: tuple(F(x["key"], x["label"], x["kind"] if x["kind"] in ("text", "long", "date", "choice") else "text", bool(x.get("must")),
                            options=("Ja", "Nein") if x["kind"] == "choice" else ()) for x in v) for k, v in a["felder"].items()}
        out = [Section(s.key, a["titel"].get(s.key) or s.title, s.fields + extra.get(s.key, ()), s.intro) for s in doc.sections]
        out += [Section(x["key"], a["titel"].get(x["key"]) or x["title"], extra.get(x["key"], ())) for x in a["eigene"]]
        order = {k: i for i, k in enumerate(a["folge"])}
        base = {s.key: i for i, s in enumerate(out)}
        # Neue Abschnitte ohne gespeicherten Platz bleiben hinter ihrem Vorgänger
        rank, last = {}, -1.0
        for s in out:
            last = order[s.key] if s.key in order else last + 0.001
            rank[s.key] = last
        return sorted(out, key=lambda s: (rank[s.key], base[s.key]))

    def locked(self, s: Section) -> bool:
        """Abschnitte mit Pflichtangaben lassen sich nicht abwählen."""
        return any(f.must for f in s.fields)

    def hidden(self, doc: Document, key: str) -> bool:
        return key in self.layout(doc.key)["aus"]

    def set_hidden(self, doc: Document, key: str, on: bool) -> None:
        a = self.layout(doc.key)["aus"]
        if on and key not in a:
            a.append(key)
        elif not on and key in a:
            a.remove(key)

    def move(self, doc: Document, key: str, by: int) -> None:
        keys = [s.key for s in self.sections(doc)]
        i = keys.index(key)
        j = min(max(i + by, 0), len(keys) - 1)
        keys.insert(j, keys.pop(i))
        self.layout(doc.key)["folge"] = keys

    def add_field(self, doc: Document, section: str, label: str, kind: str, must: bool) -> str:
        key = f"eigen.{new_id()}"
        if doc.multi:
            key = "w." + key
        self.layout(doc.key)["felder"].setdefault(section, []).append({"key": key, "label": label, "kind": kind, "must": must})
        return key

    def add_section(self, doc: Document, title: str) -> str:
        key = f"eigen-{new_id()}"
        self.layout(doc.key)["eigene"].append({"key": key, "title": title})
        return key

    def remove_own(self, doc: Document, key: str) -> None:
        a = self.layout(doc.key)
        a["eigene"] = [x for x in a["eigene"] if x["key"] != key]
        a["felder"].pop(key, None)
        a["felder"] = {k: [x for x in v if x["key"] != key] for k, v in a["felder"].items()}
        a["folge"] = [k for k in a["folge"] if k != key]

    # Aufbau als Vorlage für andere Projekte. Eigene Felder ja, eingetragene Werte nein
    def layout_template(self) -> dict:
        import copy
        return copy.deepcopy(self.p.docs["aufbau"])

    def use_template(self, template: dict) -> None:
        import copy
        if isinstance(template, dict):
            self.p.docs["aufbau"] = copy.deepcopy({k: v for k, v in template.items() if k in BY_KEY})

    # --- Termine wiederkehrender Protokolle ---
    def runs(self, doc: Document) -> list[str]:
        v = self.p.docs["termine"].get(doc.key)
        return [x for x in v if isinstance(x, str)] if isinstance(v, list) else []

    def add_run(self, doc: Document) -> str:
        run = new_id()
        self.p.docs["termine"][doc.key] = [*self.runs(doc), run]
        return run

    def remove_run(self, doc: Document, run: str) -> None:
        self.p.docs["termine"][doc.key] = [r for r in self.runs(doc) if r != run]
        for k in [k for k in self.values if k.startswith(run + "/")]:
            del self.values[k]

    # --- Vollständigkeit ---
    def applies(self, f: F, run: str = "") -> bool:
        return f.when is None or bool(f.when(self.flat(run)))

    def filled(self, f: F, run: str = "") -> bool:
        from . import auto
        if f.kind == "auto":
            return bool(auto.blocks(self, f.key, Context(run=run)))
        if f.kind == "sign":
            return True
        v = self.get(f, run)
        if f.kind == "table":
            return any(any(str(x).strip() for x in r.values()) for r in v)
        if f.kind == "checks":
            return any(isinstance(x, dict) and x.get("r") for x in v.values())
        return bool(v) and (not isinstance(v, str) or bool(v.strip()))

    def missing(self, doc: Document, run: str = "") -> list[Missing]:
        from . import auto
        out = []
        for s in self.sections(doc):
            for f in s.fields:
                if not f.must or not self.applies(f, run) or f.kind == "sign":
                    continue
                if f.kind == "auto":
                    out += [Missing(s.key, f.key, t, d) for t, d in auto.missing(self, f.key, run)]
                elif f.kind == "checks":
                    v = self.get(f, run)
                    n = sum(1 for k, _, must in f.options if must and not (isinstance(v.get(k), dict) and v[k].get("r")))
                    if n:
                        out.append(Missing(s.key, f.key, f"{f.label}: {n} offen"))
                elif not self.filled(f, run):
                    out.append(Missing(s.key, f.key, f.label))
        return out

    # --- Ausgabe ---
    def blocks(self, doc: Document, ctx: "Context | None" = None) -> list:
        """Inhalt eines Dokuments. `ctx.printed` verhindert Wiederholungen in der Gesamtdokumentation."""
        from . import auto
        ctx = ctx or Context()
        ctx.doc = doc
        a = self.layout(doc.key)
        out: list = [Title(doc.title, "Intern" if doc.internal else "")]
        if a["vor"].strip():
            out.append(Text(a["vor"].strip()))
        for s in self.sections(doc):
            if s.key in a["aus"] and not self.locked(s):
                continue
            body, pairs, again = [], [], []

            def flush():
                if pairs:
                    body.append(Pairs(pairs[:]))
                    pairs.clear()
            for f in s.fields:
                if f.quiet or not self.applies(f, ctx.run) or f.key in a["aus"] and not f.must:
                    continue
                mark = self._key(f.key, ctx.run)
                if ctx.bundle and f.kind != "sign" and mark in ctx.printed:
                    again.append(ctx.printed[mark])
                    continue
                got = self.filled(f, ctx.run)
                if not got and not f.must and not ctx.empty:
                    continue
                if f.kind == "auto":
                    new = auto.blocks(self, f.key, ctx)
                    if not new:
                        continue
                    flush()
                    body += new
                elif f.kind in ("text", "long", "date", "choice"):
                    pairs.append((f.label, self._shown(f, ctx.run)))
                elif f.kind == "multi":
                    pairs.append((f.label, "\n".join(self.get(f, ctx.run))))
                elif f.kind == "table":
                    flush()
                    if len(s.fields) > 1:
                        body.append(Heading(f.label, 3))
                    body.append(self._table(f, ctx))
                elif f.kind == "checks":
                    flush()
                    if len(s.fields) > 1:
                        body.append(Heading(f.label, 3))
                    body.append(self._checks(f, ctx))
                elif f.kind == "sign":
                    flush()
                    body.append(Sign(f.options))
                if ctx.bundle and f.kind != "sign":
                    ctx.printed[mark] = (doc.title, s.title)
            flush()
            if not body and not again:
                continue
            out.append(Heading(s.title, 2))
            if s.intro and body:
                out.append(Text(s.intro, muted=True))
            out += body
            for d, t in dict.fromkeys(again):
                out.append(Text(f"Siehe {d}, Abschnitt „{t}“.", muted=True))
        if a["nach"].strip():
            out.append(Text(a["nach"].strip()))
        return out

    def _shown(self, f: F, run: str) -> str:
        v = str(self.get(f, run)).strip()
        return german_date(v) if f.kind == "date" else v

    def _table(self, f: F, ctx) -> Table:
        rows = [[german_date(str(r.get(c[0], ""))) if c[0] in ("datum", "bis") else str(r.get(c[0], "")) for c in f.cols] for r in self.get(f, ctx.run)]
        rows = [r for r in rows if any(x.strip() for x in r)]
        if not rows or f.blank_rows > 3:
            rows += [[""] * len(f.cols) for _ in range(max(f.blank_rows - len(rows), 0 if rows else 1))]
        return Table([c[1] for c in f.cols], rows, [c[2] for c in f.cols])

    def _checks(self, f: F, ctx) -> Table:
        v = self.get(f, ctx.run)
        rows = []
        hide = self.layout(ctx.doc.key)["aus"] if ctx.doc else []
        for k, text, must in f.options:
            x = v.get(k) if isinstance(v.get(k), dict) else {}
            if not must and (f"{f.key}:{k}" in hide or not x.get("r") and not ctx.empty):
                continue
            rows.append([text, BOX.get(x.get("r", ""), ""), str(x.get("n", ""))])
        return Table(["Punkt", "Ergebnis", "Bemerkung"], rows, [52, 14, 34])


@dataclass
class Context:
    run: str = ""
    bundle: bool = False
    printed: dict = field(default_factory=dict)  # Schlüssel -> (Dokument, Abschnitt)
    members: tuple[str, ...] = ()  # Dokumente derselben Ausgabe
    empty: bool = False  # leere Wahlfelder als Formular drucken
    doc: Document | None = None

    def has(self, key: str) -> bool:
        return self.bundle and key in self.members


def german_date(v: str) -> str:
    p = v.split("-")
    return f"{p[2]}.{p[1]}.{p[0]}" if len(p) == 3 and all(x.isdigit() for x in p) and len(p[0]) == 4 else v


def bundle_members(book: Book) -> list[str]:
    """Dokumente der Gesamtdokumentation. Vorgabe: alles für den Kunden außer Aushängen und Sonderfällen."""
    v = book.p.docs.get("gesamt")
    ok = [d.key for d in DOCUMENTS if not d.internal and not d.alone]
    if isinstance(v, list):
        return [k for k in ok if k in v]
    return [d.key for d in DOCUMENTS if d.key in ok and not d.optional]


def bundle(book: Book, members=None, empty: bool = False) -> list[tuple[Document, str, list]]:
    """Alle Teile der Gesamtdokumentation: (Dokument, Termin, Inhalt)."""
    members = tuple(members if members is not None else bundle_members(book))
    printed: dict = {}
    out = []
    for d in DOCUMENTS:
        if d.key not in members:
            continue
        for run in (book.runs(d) if d.multi else [""]):
            ctx = Context(run=run, bundle=True, printed=printed, members=members, empty=empty)
            out.append((d, run, book.blocks(d, ctx)))
    return out
