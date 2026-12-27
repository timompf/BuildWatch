// Projektdaten wie in buildwatch/model.py. Unbekannte Felder bleiben unverändert erhalten.
import D from "./daten.js";

export const TEILE = ["devices", "obstacles", "zones", "cables", "notes"];
const PUNKTE = ["obstacles", "zones", "cables"];

export const neueId = () => [...crypto.getRandomValues(new Uint8Array(6))].map(b => b.toString(16).padStart(2, "0")).join("");
export const neuesProjekt = (name, customer, address) => ({ name: name || "Neues Projekt", customer, address, sheets: [], photos: [] });
export const neuerPlan = o => ({ name: "Plan", id: neueId(), image_ext: "png", width: 0, height: 0, m_per_px: null, scale_source: "",
  attribution: "", geo: null, ground: "Außen", floors: [], devices: [], obstacles: [], zones: [], cables: [], notes: [], ...o });

const zahl = v => typeof v === "number" && Math.abs(v) < 1e9;
const text = v => typeof v === "string";

/** Prüft ein geladenes Projekt und ergänzt fehlende Listen. Wirft bei unbrauchbaren Daten. */
export function pruefe(p) {
  const muss = ok => { if (!ok) throw new Error("Die Datei ist beschädigt oder keine BuildWatch-Projektdatei."); };
  muss(p && typeof p === "object" && !Array.isArray(p));
  for (const k of ["name", "customer", "address"]) muss(text(p[k] ??= ""));
  muss(Array.isArray(p.sheets ??= []) && Array.isArray(p.photos ??= []) && (p.variants === undefined || Array.isArray(p.variants)));
  for (const f of p.photos) {
    muss(f && /^[\w-]+$/.test(f.id) && /^\w+$/.test(f.image_ext ??= "jpg") && text(f.caption ??= "") && text(f.device ??= ""));
  }
  for (const s of [...p.sheets, ...(p.variants ?? []).flatMap(v => v.sheets ?? [])]) {
    muss(s && /^[\w-]+$/.test(s.id) && /^\w+$/.test(s.image_ext ??= "png") && text(s.name ??= "Plan"));
    muss(zahl(s.width ??= 0) && zahl(s.height ??= 0) && ((s.m_per_px ??= null) === null || (zahl(s.m_per_px) && s.m_per_px > 0)));
    muss(text(s.ground ??= "Außen") && Array.isArray(s.floors ??= []) && s.floors.every(f => f && text(f.id) && text(f.name)));
    for (const t of TEILE) {
      muss(Array.isArray(s[t] ??= []));
      for (const e of s[t]) {
        muss(e && text(e.id) && text(e.floor ??= "") && (e.also === undefined || Array.isArray(e.also)));
        const ring = r => Array.isArray(r) && r.every(q => Array.isArray(q) && zahl(q[0]) && zahl(q[1]));
        if (PUNKTE.includes(t)) muss(ring(e.points ??= []) && (t !== "obstacles" || (e.holes ??= []).every(ring)));
        else muss(zahl(e.x) && zahl(e.y));
      }
    }
  }
  return p;
}

/** Bilder eines Projekts: Pfad in der Projektdatei. */
export const bildPfad = s => `plan/${s.id}.${s.image_ext}`;
export const fotoPfad = f => `foto/${f.id}.${f.image_ext}`;
export const bilder = p => new Set([...p.sheets, ...(p.variants ?? []).flatMap(v => v.sheets ?? [])].map(bildPfad).concat(p.photos.map(fotoPfad)));

export const geschosse = e => [e.floor ?? "", ...(e.also ?? [])];
export const auf = (s, liste, g) => s[liste].filter(e => geschosse(e).includes(g));
export const geschossName = (s, g) => s.floors.find(f => f.id === g)?.name ?? s.ground;
export const finde = (s, id) => { for (const t of TEILE) { const e = s[t].find(e => e.id === id); if (e) return [t, e]; } return [null, null]; };
export const entferne = (s, id) => { for (const t of TEILE) s[t] = s[t].filter(e => e.id !== id); };

export const neueNotiz = (x, y, floor) => ({ text: "", x, y, numbered: true, id: neueId(), floor, also: [] });
export const neuesHindernis = (kind, points, floor, closed = true) => ({ kind, points, height: D.hindernisse[kind].hoehe, closed, solid: closed && D.hindernisse[kind].fest,
  holes: [], name: "", id: neueId(), floor, also: [] });
/** Leuchte wie `catalog.create` und `catalog.next_name`, übrige Felder ergänzt das Programm. */
export function neueLeuchte(p, x, y, floor) {
  const k = D.leuchte.kuerzel, nr = p.sheets.flatMap(s => s.devices).map(d => d.name?.startsWith(k) && /^\d+$/.test(d.name.slice(k.length)) ? +d.name.slice(k.length) : 0);
  return { type: "lamp", x, y, name: k + String(Math.max(0, ...nr) + 1).padStart(2, "0"), ...D.leuchte.vorgabe, id: neueId(), floor };
}

// --- Bäume: gleichmäßiger Ring um den Stamm wie in buildwatch/trees.py ---
const SEITEN = 16;
export const ring = ([x, y], r) => Array.from({ length: SEITEN }, (_, i) => [x + r * Math.cos(2 * Math.PI * i / SEITEN), y + r * Math.sin(2 * Math.PI * i / SEITEN)]);
export const stamm = o => [0, 1].map(k => o.points.reduce((n, q) => n + q[k], 0) / o.points.length);
export const krone = o => { const c = stamm(o); return o.points.reduce((n, q) => n + abstand(c, q), 0) / o.points.length; };
export const istBaum = o => { // Krone über den Durchmesser änderbar
  if (o?.kind !== "tree" || o.points.length !== SEITEN) return false;
  const c = stamm(o), r = krone(o);
  return r > 0 && o.points.every(q => Math.abs(abstand(c, q) - r) < .02 * r);
};
export const neueZone = (s, kind, points, floor) => ({ kind, name: `${kind === "watch" ? "Zone" : "Privat"} ${s.zones.filter(z => z.kind === kind).length + 1}`,
  points, level: 1, need: null, masked: false, cut: [], id: neueId(), floor, also: [] });

// --- Nummern der Notizen, gleich gezählt wie in buildwatch/notes.py ---
const teile = name => name.split(/(\d+)/).filter(Boolean);
export function vergleiche(a, b) {
  const x = teile(a), y = teile(b);
  for (let i = 0; i < Math.min(x.length, y.length); i++) {
    const nx = /^\d+$/.test(x[i]), ny = /^\d+$/.test(y[i]);
    if (nx !== ny) return nx ? -1 : 1;
    if (nx ? +x[i] !== +y[i] : x[i] !== y[i]) return (nx ? +x[i] < +y[i] : x[i] < y[i]) ? -1 : 1;
  }
  return x.length - y.length;
}
export function notizen(p) {
  const out = [];
  for (const s of p.sheets) {
    for (const d of s.devices.filter(d => d.note?.trim()).sort((a, b) => vergleiche(a.name ?? "", b.name ?? "")))
      out.push({ nr: out.length + 1, id: d.id, plan: s, geraet: d, text: d.note.trim() });
    for (const n of s.notes) if (n.numbered && n.text?.trim()) out.push({ nr: out.length + 1, id: n.id, plan: s, geraet: null, text: n.text.trim() });
  }
  return out;
}

// --- Geometrie in Bildpixeln ---
export const abstand = (a, b) => Math.hypot(a[0] - b[0], a[1] - b[1]);
export const laenge = e => e.points.reduce((n, q, i) => i ? n + abstand(q, e.points[i - 1]) : n, e.closed && e.points.length ? abstand(e.points.at(-1), e.points[0]) : 0);
export const flaeche = pts => Math.abs(pts.reduce((n, [x, y], i) => { const [u, v] = pts[(i + 1) % pts.length]; return n + x * v - u * y; }, 0)) / 2;
export function innen([x, y], pts) {
  let r = false;
  for (let i = 0, j = pts.length - 1; i < pts.length; j = i++) {
    const [a, b] = pts[i], [c, d] = pts[j];
    if (b > y !== d > y && x < (c - a) * (y - b) / (d - b) + a) r = !r;
  }
  return r;
}
export function zurStrecke(q, a, b) {
  const dx = b[0] - a[0], dy = b[1] - a[1], n = dx * dx + dy * dy;
  const t = n ? Math.max(0, Math.min(1, ((q[0] - a[0]) * dx + (q[1] - a[1]) * dy) / n)) : 0;
  return abstand(q, [a[0] + t * dx, a[1] + t * dy]);
}
/** Punkt in der Fläche für die Beschriftung: Mitte des breitesten Stücks auf mehreren Höhen. */
export function beschriftung(pts) {
  const ys = pts.map(p => p[1]), lo = Math.min(...ys), hi = Math.max(...ys);
  let best = [...pts[0]], breit = -1;
  for (const t of [0.5, 0.4, 0.6, 0.25, 0.75]) {
    const y = lo + (hi - lo) * t, xs = [];
    pts.forEach(([a, b], i) => { const [c, d] = pts[(i + 1) % pts.length]; if (b > y !== d > y) xs.push(a + (y - b) * (c - a) / (d - b)); });
    xs.sort((a, b) => a - b);
    for (let i = 0; i + 1 < xs.length; i += 2) if (xs[i + 1] - xs[i] > breit * 1.15) { breit = xs[i + 1] - xs[i]; best = [(xs[i] + xs[i + 1]) / 2, y]; }
  }
  return best;
}

/** Nächste Ecke einer begonnenen Fläche ausrichten: 45°-Schritte zur letzten Kante, dazu rechtwinklig zum Anfang. */
export function ausrichten(punkte, q, nah) {
  if (!punkte.length) return q;
  const a = punkte.at(-1), v = punkte.at(-2);
  const r = abstand(a, q);
  if (r < 1e-6) return q;
  const basis = v ? Math.atan2(a[1] - v[1], a[0] - v[0]) : 0, w = Math.atan2(q[1] - a[1], q[0] - a[0]);
  const schritt = Math.PI / 4, ziel = basis + Math.round((w - basis) / schritt) * schritt;
  if (Math.abs(w - ziel) > 7 * Math.PI / 180) return q;
  const e = [Math.cos(ziel), Math.sin(ziel)];
  let l = r * Math.cos(w - ziel);
  if (punkte.length > 1) {
    const f = punkte[0], zu = (f[0] - a[0]) * e[0] + (f[1] - a[1]) * e[1];
    if (zu > 0 && Math.abs(zu - l) < nah) l = zu;
  }
  return [a[0] + e[0] * l, a[1] + e[1] * l];
}
