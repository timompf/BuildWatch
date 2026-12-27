// Kartenrechnung wie in buildwatch/geo.py
import LAENDER from "./laender.js";
import { innen } from "./model.js";

export const R = 6378137, WELT = 2 * Math.PI * R, rad = g => g * Math.PI / 180;
export const hin = (lat, lon) => [R * rad(lon), R * Math.log(Math.tan(Math.PI / 4 + rad(lat) / 2))];
export const her = (x, y) => [(2 * Math.atan(Math.exp(y / R)) - Math.PI / 2) * 180 / Math.PI, x / R * 180 / Math.PI];
export const kachelPx = q => q.wms ? 512 : 256;
export const feinheit = (q, z) => WELT / kachelPx(q) / 2 ** z; // Mercator-Meter je Bildpunkt einer Kachel
export const boden = (lat, k) => k * Math.cos(rad(lat));

export function kachelUrl(q, x, y, z) {
  if (!q.wms) return q.url.replace("{x}", x).replace("{y}", y).replace("{z}", z);
  const g = WELT / 2 ** z, x0 = x * g - WELT / 2, y1 = WELT / 2 - y * g;
  return q.url.replace("{bbox}", [x0, y1 - g, x0 + g, y1].map(v => v.toFixed(3)).join(",")).replace("{w}", 512).replace("{h}", 512);
}

let grenzen;
/** Bundesland eines Ortes wie „DE-NI“, außerhalb Deutschlands leer. An den Grenzen auf einige hundert Meter genau. */
export function land(lat, lon) {
  grenzen ??= Object.entries(LAENDER).map(([name, ringe]) => ({ name, ringe: ringe.map(r => {
    const out = [];
    for (let i = 0, x = 0, y = 0; i < r.length; i += 2) out.push([x += r[i], y += r[i + 1]]);
    return out;
  }) }));
  const p = [lon * 1000, lat * 1000];
  return grenzen.find(g => g.ringe.filter(r => innen(p, r)).length % 2)?.name ?? ""; // Löcher zählen doppelt
}

export function kurz(name, a = {}) {
  const teile = name.split(",").map(t => t.trim());
  const erst = a.road && a.house_number ? `${a.road} ${a.house_number}` : teile.length > 1 && /^\d+\s?[a-z]?$/i.test(teile[0]) ? `${teile[1]} ${teile[0]}` : teile[0];
  const ort = ["city", "town", "village", "municipality"].map(k => a[k]).find(Boolean) ?? "", platz = [a.postcode, ort].filter(Boolean).join(" ");
  return platz && ort !== erst ? `${erst}, ${platz}` : erst;
}

export function umrissAbfrage([s, w, n, o]) {
  const b = [s, w, n, o].map(v => v.toFixed(6)).join(",");
  return `[out:json][timeout:25];(way["building"](${b});relation["building"]["type"="multipolygon"](${b}););out tags geom;`;
}

export function hoehe(t = {}) {
  const z = s => { const m = /^\s*(\d+(?:[.,]\d+)?)/.exec(s ?? ""); return m ? +m[1].replace(",", ".") : 0; };
  return z(t.height) || (z(t["building:levels"]) ? z(t["building:levels"]) * 3 + 1.5 : ["garage", "garages", "shed", "carport"].includes(t.building) ? 3 : 6);
}

/** Setzt Teilstücke eines Umrisses zu geschlossenen Ringen zusammen. */
export function ringe(linien) {
  const rest = linien.filter(l => l.length > 1).map(l => [...l]), out = [], gleich = (a, b) => Math.hypot(a[0] - b[0], a[1] - b[1]) < 1e-6;
  while (rest.length) {
    const r = rest.pop();
    while (!gleich(r[0], r.at(-1))) {
      const i = rest.findIndex(l => gleich(l[0], r.at(-1)) || gleich(l.at(-1), r.at(-1)));
      if (i < 0) break;
      const l = rest.splice(i, 1)[0];
      if (!gleich(l[0], r.at(-1))) l.reverse();
      r.push(...l.slice(1));
    }
    if (gleich(r[0], r.at(-1)) && r.length > 3) out.push(r.slice(0, -1));
  }
  return out;
}

/** Je Gebäude Umriss, Höhe und Innenhöfe in Bildpixeln. `lage` = [x, y, Mercator-Meter je Pixel] */
export function umrisse(daten, lage) {
  if (!Array.isArray(daten?.elements) || /error/.test(daten.remark ?? "")) throw new Error("Der Kartendienst ist überlastet.");
  const px = e => (e.geometry ?? []).filter(Boolean).map(p => { const [x, y] = hin(p.lat, p.lon); return [(x - lage[0]) / lage[2], (lage[1] - y) / lage[2]]; });
  const out = [];
  for (const e of daten.elements) {
    const h = hoehe(e.tags);
    if (e.type === "relation") {
      const m = e.members ?? [], hoefe = ringe(m.filter(x => x.role === "inner").map(px));
      for (const r of ringe(m.filter(x => x.role !== "inner").map(px))) out.push([r, h, hoefe.filter(i => i.every(q => innen(q, r)) || innen(i[0], r))]);
    } else for (const r of ringe([px(e)])) out.push([r, h, []]);
  }
  return out;
}
