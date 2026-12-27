// Zeichnet einen Plan wie buildwatch/ui/render.py, Symbole und Schrift in Bildschirmgröße.
import D from "./daten.js";
import { auf, beschriftung, abstand, flaeche, stamm, istBaum } from "./model.js";

export const MARKE = "#E0218A", TINTE = "#1A2A37";
const NOTIZ = "#FFDD57";
export const HIND = { wall: "#22313D", glass: "#2C9BC4", hedge: "#3F7D3A", building: "#5B4A3F", area: "#0C7C6C", tree: "#2F7A45", object: "#7D5A2A" };
export const LICHT = "#F2B200";
const GRUPPE = { video: "#1D4F91", net: "#4E5D68", intrusion: "#7A3FA0", fire: "#B3261E", access: "#1F7A4D" };
const KABEL = { cat7: "#C05A00", cat6a: "#C05A00", fiber: "#0C8A9A", alarm: "#7A3FA0", alarm4: "#7A3FA0", alarm_e30: "#D81B60", alarm4_e30: "#D81B60", power: "#B3261E", power_e30: "#B3261E" };

export const meter = (m, n = 2) => m.toFixed(n).replace(".", ",") + " m";
export const quadrat = m => (m < 100 ? m.toFixed(1).replace(".", ",") : Math.round(m).toLocaleString("de-DE")) + " m²";
export const stufen = p => D.stufen[p.settings?.norm] ?? D.stufen.iec;

function pfad(c, ringe, zu = true) {
  c.beginPath();
  for (const r of ringe) { r.forEach(([x, y], i) => i ? c.lineTo(x, y) : c.moveTo(x, y)); if (zu) c.closePath(); }
}

export function schild(c, u, x, y, text, { bg = "#fff", fg = TINTE, px = 12, mitte = true, fett = false } = {}) {
  c.save();
  c.translate(x, y); c.scale(u, u);
  c.font = `${fett ? 600 : 500} ${px}px Barlow, sans-serif`;
  const z = text.split("\n"), w = Math.max(...z.map(t => c.measureText(t).width)) + 10, h = z.length * px * 1.25 + 4;
  c.globalAlpha *= 0.9; c.fillStyle = bg;
  c.beginPath(); c.roundRect(mitte ? -w / 2 : 0, 0, w, h, 3); c.fill();
  c.globalAlpha /= 0.9; c.fillStyle = fg; c.textAlign = "center"; c.textBaseline = "middle";
  z.forEach((t, i) => c.fillText(t, mitte ? 0 : w / 2, 2 + px * 1.25 * (i + 0.5)));
  c.restore();
}

let raster = null;
function schraffur(c, u) {
  if (!raster) {
    raster = new OffscreenCanvas(8, 8);
    const r = raster.getContext("2d");
    r.strokeStyle = "#5A6670"; r.lineWidth = 1;
    r.beginPath(); r.moveTo(-2, 10); r.lineTo(10, -2); r.moveTo(-2, 2); r.lineTo(2, -2); r.moveTo(6, 10); r.lineTo(10, 6); r.stroke();
  }
  const m = c.createPattern(raster, "repeat");
  m.setTransform(new DOMMatrix([u, 0, 0, u, 0, 0]));
  return m;
}

function hindernis(c, u, o, sel, mpp, blass) {
  const f = sel ? MARKE : HIND[o.kind] ?? HIND.wall;
  c.save();
  c.strokeStyle = c.fillStyle = f; c.lineJoin = c.lineCap = "round";
  if (o.kind === "area" || o.solid) {
    pfad(c, [o.points, ...(o.holes ?? [])]);
    c.globalAlpha *= o.kind === "area" ? 0.1 : blass ? 0.16 : 0.45; c.fill("evenodd");
    c.globalAlpha = 1; c.lineWidth = (sel ? 2.6 : 1.8) * u;
    if (o.kind === "area") c.setLineDash([6 * u, 5 * u]);
  } else {
    pfad(c, [o.points], o.closed);
    c.lineWidth = o.kind === "wall" ? Math.max(3.2 * u, mpp ? 0.12 / mpp : 0) : (o.kind === "hedge" ? 4.5 : 3) * u;
    if (o.kind === "hedge") c.setLineDash([0.1, 8 * u]);
  }
  c.stroke();
  if (o.kind === "tree" && o.solid) { c.beginPath(); c.arc(...stamm(o), 3 * u, 0, 7); c.fill(); }
  c.restore();
}

function zone(c, u, z, sel, lv) {
  c.save();
  pfad(c, [z.points]);
  if (z.kind === "private") {
    c.fillStyle = z.masked ? "rgba(40,48,56,.6)" : schraffur(c, u); c.fill();
    c.strokeStyle = sel ? MARKE : "#36424B"; c.setLineDash([7 * u, 5 * u]);
  } else {
    const f = lv[Math.min(z.level ?? 1, lv.length - 1)].farbe;
    c.globalAlpha = 0.16; c.fillStyle = f; c.fill(); c.globalAlpha = 1;
    c.strokeStyle = sel ? MARKE : f;
  }
  c.lineWidth = (sel ? 3 : 2.2) * u; c.lineJoin = "round"; c.stroke();
  c.restore();
}

/** Beleuchtete Fläche ohne Verdeckung, die rechnet das Programm. */
function schein(c, u, d, r) {
  const w = Math.min(d.hfov ?? 360, 360) * Math.PI / 360, a = ((d.bearing ?? 90) - 90) * Math.PI / 180;
  c.save(); c.beginPath();
  if (w < Math.PI) c.moveTo(d.x, d.y);
  c.arc(d.x, d.y, r, a - w, a + w); c.closePath();
  c.fillStyle = c.strokeStyle = LICHT; c.globalAlpha = .22; c.fill(); c.globalAlpha = .9; c.lineWidth = 1.4 * u; c.stroke(); c.restore();
}

function geraet(c, u, d, sel, mpp) {
  const t = D.geraete[d.type], f = GRUPPE[t?.gruppe] ?? GRUPPE.net, lampe = d.type === "lamp";
  if (lampe && mpp && d.range_m > 0) schein(c, u, d, d.range_m / mpp);
  c.save();
  c.translate(d.x, d.y); c.scale(u, u);
  if (t?.bereich && !lampe) { // nur die Blickrichtung, den Sichtbereich rechnet das Programm
    c.fillStyle = f; c.globalAlpha = 0.25;
    for (const k of d.heads?.length ? d.heads : [0]) {
      const a = ((d.bearing ?? 90) + k - 90) * Math.PI / 180, h = Math.min(d.hfov ?? 90, 360) * Math.PI / 360;
      c.beginPath(); c.moveTo(0, 0); c.arc(0, 0, 38, a - h, a + h); c.closePath(); c.fill();
    }
    c.globalAlpha = 1;
  }
  c.beginPath(); c.arc(0, 0, 10, 0, 7); c.fillStyle = lampe ? LICHT : f; c.fill();
  c.lineWidth = sel ? 4 : 2; c.strokeStyle = sel ? MARKE : lampe ? TINTE : "#fff"; c.stroke();
  if (lampe) { c.fillStyle = TINTE; c.font = "600 13px Barlow, sans-serif"; c.textAlign = "center"; c.textBaseline = "middle"; c.fillText(D.leuchte.kuerzel, 0, 1); }
  c.restore();
}

/** Setzt Namen dorthin, wo sie weder Symbole noch andere Namen verdecken. Ohne freie Stelle erst beim Heranzoomen. */
function namen(c, u, liste, belegt) {
  c.font = "500 12px Barlow, sans-serif";
  for (const { x, y, r, text, immer } of liste) {
    const b = c.measureText(text).width + 10, h = 19, a = x / u, o = y / u;
    const stellen = r ? [[a, o + r], [a, o - r - h], [a + r + b / 2, o - h / 2], [a - r - b / 2, o - h / 2]] : [[a, o - 9], [a, o + 14], [a, o - 32]];
    const kasten = ([p, q]) => [p - b / 2, q, p + b / 2, q + h], frei = k => belegt.every(n => k[2] <= n[0] || k[0] >= n[2] || k[3] <= n[1] || k[1] >= n[3]);
    const s = stellen.find(p => frei(kasten(p))) ?? (immer && stellen[0]);
    if (!s) continue;
    belegt.push(kasten(s));
    schild(c, u, s[0] * u, s[1] * u, text);
  }
}

function nummer(c, u, x, y, t, sel) {
  c.save();
  c.translate(x, y); c.scale(u, u);
  const w = 24 + 7 * Math.max(t.length - 1, 0);
  c.beginPath(); c.roundRect(-w / 2, -12, w, 24, 12);
  c.fillStyle = NOTIZ; c.fill(); c.lineWidth = sel ? 3 : 1.4; c.strokeStyle = sel ? MARKE : TINTE; c.stroke();
  c.fillStyle = TINTE; c.font = "600 14px Barlow, sans-serif"; c.textAlign = "center"; c.textBaseline = "middle"; c.fillText(t, 0, 1);
  c.restore();
}

export const kantenmasse = (c, u, pts, mpp, zu = true) => pts.forEach((a, i) => {
  const b = pts[i + 1] ?? (zu ? pts[0] : null);
  if (b && mpp && abstand(a, b) / u > 46) schild(c, u, (a[0] + b[0]) / 2, (a[1] + b[1]) / 2 - 9 * u, meter(abstand(a, b) * mpp), { bg: MARKE, fg: "#fff" });
});

/** `u`: Bildpixel je Bildschirmpunkt. `nr`: Nummern der Notizen je ID. */
export function plan(c, { projekt, blatt: s, bild, geschoss: g, auswahl, nr, u }) {
  const mpp = s.m_per_px, lv = stufen(projekt), sel = e => e.id === auswahl;
  c.fillStyle = "#fff"; c.fillRect(0, 0, s.width, s.height);
  if (bild) { c.imageSmoothingEnabled = u > 0.34; c.drawImage(bild, 0, 0, s.width, s.height); }
  if (s.dim > 0) { c.globalAlpha = Math.min(s.dim, 0.9); c.fillRect(0, 0, s.width, s.height); c.globalAlpha = 1; }
  if (g) for (const o of auf(s, "obstacles", "")) if (o.kind === "building") hindernis(c, u, o, false, mpp, true);
  const eigene = auf(s, "obstacles", g), zonen = auf(s, "zones", g).filter(z => z.points.length > 2);
  for (const o of eigene) hindernis(c, u, o, sel(o), mpp, s.floors.length && o.kind === "building");
  for (const z of zonen) zone(c, u, z, sel(z), lv);
  for (const k of auf(s, "cables", g)) {
    c.save(); c.lineJoin = c.lineCap = "round"; pfad(c, [k.points], false);
    c.lineWidth = 5 * u; c.strokeStyle = "#fff"; c.stroke(); c.lineWidth = 2.4 * u; c.strokeStyle = KABEL[k.kind] ?? KABEL.cat7; c.stroke(); c.restore();
  }
  const geraete = auf(s, "devices", g).filter(d => !d.rack);
  for (const d of geraete) geraet(c, u, d, sel(d), mpp);
  const n = auf(s, "notes", g), mitte = (e, text) => { const [x, y] = beschriftung(e.points); return { x, y, text, immer: sel(e) }; };
  const punkt = (x, y, r) => [x / u - r, y / u - r, x / u + r, y / u + r];
  namen(c, u, [
    ...geraete.filter(d => d.name).sort((a, b) => sel(b) - sel(a)).map(d => ({ x: d.x, y: d.y, r: 14, text: d.name, immer: sel(d) })),
    ...zonen.map(z => mitte(z, z.name || (z.kind === "private" ? "Privatbereich" : "Zone"))),
    ...eigene.filter(o => o.name && ["object", "tree"].includes(o.kind)).map(o => mitte(o, o.name)),
  ], [...geraete.map(d => punkt(d.x, d.y, 11)), ...n.filter(e => e.numbered).map(e => punkt(e.x, e.y, 12)), ...geraete.filter(d => nr.has(d.id)).map(d => punkt(d.x + 16 * u, d.y - 16 * u, 12))]);
  for (const e of n) if (!e.numbered) schild(c, u, e.x, e.y, e.text || "Text", { bg: "#FFF6CC", px: 13, mitte: false, fg: sel(e) ? MARKE : TINTE });
  for (const d of geraete) if (nr.has(d.id)) nummer(c, u, d.x + 16 * u, d.y - 16 * u, String(nr.get(d.id)), false);
  for (const e of n) if (e.numbered) nummer(c, u, e.x, e.y, String(nr.get(e.id) ?? "?"), sel(e));
  const e = [...eigene, ...zonen].find(sel);
  if (e && !istBaum(e)) {
    kantenmasse(c, u, e.points, mpp, e.closed !== false);
    if (e.points.length <= 60) griffe(c, u, e);
  }
}

export const mitten = e => e.points.flatMap((a, i) => {
  const b = e.points[i + 1] ?? (e.closed !== false ? e.points[0] : null);
  return b ? [[(a[0] + b[0]) / 2, (a[1] + b[1]) / 2]] : [];
});
function griffe(c, u, e) {
  c.lineWidth = 2 * u; c.strokeStyle = MARKE; c.fillStyle = "#fff";
  for (const [x, y] of e.points) { c.beginPath(); c.arc(x, y, 8 * u, 0, 7); c.fill(); c.stroke(); }
}

/** Runde Länge, die in `max` Punkte passt: [Punkte, Text] */
export function massstab(max, mProPunkt) {
  const m = max * mProPunkt, e = 10 ** Math.floor(Math.log10(m)), v = [5, 2, 1].find(k => k * e <= m) * e;
  return [v / mProPunkt, v >= 1000 ? `${v / 1000} km` : v >= 1 ? `${v} m` : `${Math.round(v * 100)} cm`];
}
export const groesse = (e, mpp) => mpp ? quadrat((flaeche(e.points) - (e.holes ?? []).reduce((n, h) => n + flaeche(h), 0)) * mpp * mpp) : "";
