"""Datenblatt der Brand- und Einbruchmeldetechnik: alles, was BuildWatch über ein Modell weiß, und was offen ist."""
from __future__ import annotations

from html import escape

from .. import alarm, catalog, power
from .render import num

OPEN = "nicht bekannt"
REMARKS = {"unsicher": "Die Angaben sind widersprüchlich oder nicht bestätigt.", "eingestellt": "Laut Hersteller nicht mehr lieferbar."}


def html(m: alarm.Model, colors: dict) -> str:
    t = catalog.get(m.type_key)
    group, source, url = alarm.MAKERS[m.maker]
    muted = colors["muted"]

    def table(rows):
        return '<table width="100%" cellspacing="0" cellpadding="4">' + "".join(
            f'<tr><td width="30%" style="color:{muted}">{escape(a)}</td><td>{escape(b)}</td></tr>' for a, b in rows if b) + "</table>"
    head = lambda x: f'<h3 style="margin-top:14px;margin-bottom:2px">{x}</h3>'
    names = {k: name for _, marks in alarm.MARKS for k, name, *_ in marks}
    own = alarm.marks(m)
    d = t.defaults
    area = ""
    if t.coverage == "sector":
        a, r = m.hfov or d["hfov"], m.range_m or d["range_m"]
        guess = [n for n, v in (("Winkel", m.hfov), ("Reichweite", m.range_m)) if not v]
        area = f"{num(a, 0)}°, {num(r, 0 if r % 1 == 0 else 1)} m" + (f" ({' und '.join(guess)}: üblicher Wert, vom Hersteller nicht bekannt)" if guess else "")
    link = (f' <a style="color:{colors["accent"]}" href="{url}">Seite des Herstellers</a>' if url else "")
    return f"""<h2 style="margin-bottom:0">{escape(m.name)}</h2>
<p style="color:{muted};margin-top:2px">{escape(t.label)}, {escape(catalog.GROUPS[group])}</p>
{f'<p style="color:{colors["bad"]}">{REMARKS[m.remark]}</p>' if m.remark else ""}
{head("Gerät")}{table([
    ("Beschreibung", m.text or m.model),
    ("Merkmale", ", ".join(names[k] for k in names if k in own)),
    ("Reichweite", f"{num(m.range_m, 0 if m.range_m % 1 == 0 else 1)} m" if m.range_m else ""),
    ("Winkel", f"{num(m.hfov, 0)}°" if m.hfov else ""),
])}
{head("Strom und Anschluss")}{table(power.device_facts(m.name))}
{f'<p style="color:{muted}">{escape(electric)}</p>' if (electric := power.device_source(m.name)) else ""}
{head("Bestellung und Anerkennung")}{table([
    ("Artikelnummer", m.article or OPEN),
    ("VdS-Anerkennung", m.vds or OPEN),
    ("VdS-Klasse", (m.vds_class or OPEN) if group == "intrusion" else ""),
])}
{head("Im Plan")}{table([
    ("Kennzeichen", f"{t.prefix}01, {t.prefix}02 …"),
    ("Montagehöhe", f"{num(d['height'])} m, änderbar"),
    ("Überwachungsbereich", area),
])}
<p style="color:{muted}">Zusammenfassung von BuildWatch, Stand {alarm.STAND}. Quelle: {escape(source)}.
Lieferbarkeit und Anerkennung vor der Bestellung beim Hersteller prüfen.{link}</p>"""
