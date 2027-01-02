// Bausteine der Oberfläche und die Brücke zum Gerät
export const $ = q => document.querySelector(q);

/** Element bauen. Texte landen immer als Text im Dokument, nie als HTML. */
export function h(art, eig = {}, ...kinder) {
  const e = document.createElement(art);
  for (const [k, v] of Object.entries(eig)) {
    if (k.startsWith("on")) e.addEventListener(k.slice(2), v);
    else if (k in e && k !== "list") e[k] = v;
    else if (v !== false && v != null) e.setAttribute(k, v);
  }
  e.append(...kinder.flat().filter(k => k != null && k !== false));
  return e;
}

const PFADE = {
  zurueck: "M15 5l-7 7 7 7", undo: "M9 7H15a5 5 0 0 1 0 10H8M9 7l3-3M9 7l3 3", redo: "M15 7H9a5 5 0 0 0 0 10h7M15 7l-3-3M15 7l-3 3",
  liste: "M9 6h11M9 12h11M9 18h11M4 6h.01M4 12h.01M4 18h.01", teilen: "M12 15V4M8 8l4-4 4 4M5 13v6h14v-6",
  zeiger: "M6 4l12 7-5.5 1.5L10 18z", notiz: "M5 4h14v11l-5 5H5zM14 20v-5h5M8.500 9h7M8.500 12.500h4", gebaeude: "M4 20V9l8-5 8 5v11zM10 20v-5h4v5",
  standort: "M12 2v3M12 19v3M2 12h3M19 12h3M12 5a7 7 0 1 0 0 14a7 7 0 0 0 0-14M12 10a2 2 0 1 0 0 4a2 2 0 0 0 0-4",
  zone: "M5 7l13-2 2 11-9 4-7-5z", privat: "M5 6h14v12H5zM5 12l6-6M5 18L17 6M11 18l8-8", ganz: "M4 9V4h5M15 4h5v5M20 15v5h-5M9 20H4v-5",
  messen: "M3 16L16 3l5 5L8 21zM7 12l2 2M10 9l3 3M13 6l2 2", kamera: "M4 8h4l1.500-3h5L16 8h4v11H4zM12 16.500a3.500 3.500 0 1 0 0-7 3.500 3.500 0 0 0 0 7",
  hindernis: "M12 3l8 4.500v9L12 21l-8-4.500v-9zM4 7.500l8 4.500 8-4.500M12 12v9", leuchte: "M9 18h6M10 21h4M12 3a6 6 0 0 0-3.500 10.900V15h7v-1.100A6 6 0 0 0 12 3",
  mehr: "M12 5h.01M12 12h.01M12 19h.01", zu: "M6 6l12 12M18 6L6 18", karte: "M9 4L3 6v14l6-2 6 2 6-2V4l-6 2zM9 4v14M15 6v14",
  bild: "M4 5h16v14H4zM4 16l5-5 4 4 3-3 4 4M15 9h.01", blatt: "M4 4h16v16H4zM4 9.300h16M4 14.700h16M9.300 4v16M14.700 4v16", suche: "M11 18a7 7 0 1 0 0-14 7 7 0 0 0 0 14M16 16l5 5",
  info: "M12 3a9 9 0 1 0 0 18a9 9 0 0 0 0-18M12 11v5M12 8h.01", minus: "M5 12h14", runter: "M7 10l5 5 5-5", sichern: "M12 4v11M8 11l4 4 4-4M5 19h14",
  tonne: "M4 7h16M9 7V4h6v3M6 7l1 13h10l1-13M10 11v5M14 11v5",
  winkel: "M5 4v15h15M5 13h6v6", haken: "M5 13l4 4L19 7", ebenen: "M12 4l9 5-9 5-9-5zM3 14l9 5 9-5", stift: "M5 19l1-4L16 5l3 3L9 18z", plus: "M12 5v14M5 12h14",
};
export function icon(name) {
  const s = document.createElementNS("http://www.w3.org/2000/svg", "svg"), p = document.createElementNS(s.namespaceURI, "path");
  s.setAttribute("viewBox", "0 0 24 24"); s.setAttribute("aria-hidden", "true"); p.setAttribute("d", PFADE[name]);
  if (["mehr"].includes(name)) s.style.strokeWidth = 3.5;
  s.append(p);
  return s;
}
export const knopf = (name, titel, onclick, eig = {}) => h("button", { type: "button", className: "icon", "aria-label": titel, title: titel, onclick, ...eig }, icon(name));
export const wahl = (sym, titel, text, onclick) => h("button", { type: "button", className: "wahl", onclick }, icon(sym), h("span", {}, titel, text && h("span", {}, text)));
export const feld = (name, eingabe) => h("label", { className: "feld" }, h("span", {}, name), eingabe);

let uhr = 0;
export function meldung(text) {
  const m = $("#meldung");
  m.textContent = text; m.classList.add("da");
  clearTimeout(uhr); uhr = setTimeout(() => m.classList.remove("da"), Math.max(4500, text.length * 90));
}

/** Inhalt ersetzen, ohne dass Tastatur und Vorlesehilfe ihre Stelle verlieren. */
export function tausche(e, kinder) {
  const a = document.activeElement, drin = a !== e && e.contains(a), kennung = x => x.tagName + (x.ariaLabel || x.textContent);
  const alt = drin && kennung(a);
  e.replaceChildren(...kinder.filter(Boolean));
  if (!drin) return;
  const z = [...e.querySelectorAll("button, select, [type=checkbox]")].find(x => !x.disabled && kennung(x) === alt) ?? e.querySelector("h2");
  if (z?.tagName === "H2") z.tabIndex = -1;
  z?.focus({ preventScroll: true });
}

let fensterNr = 0;
/** Fenster zeigen. `bau(fertig)` liefert den Inhalt, das Ergebnis ist der Wert von `fertig` oder undefined. */
export function fenster(bau, klasse = "") {
  return new Promise(ja => {
    let wert;
    const d = h("dialog", { className: klasse, onclose: () => { d.remove(); ja(wert); }, onclick: e => { const b = d.getBoundingClientRect(); if (e.target === d && (e.clientX < b.left || e.clientX > b.right || e.clientY < b.top || e.clientY > b.bottom)) d.close(); } });
    d.append(...[bau(v => { wert = v; d.close(); })].flat());
    const t = d.querySelector("h2");
    if (t) { t.id ||= `fenster${++fensterNr}`; d.setAttribute("aria-labelledby", t.id); } else d.ariaLabel = "Foto";
    document.body.append(d);
    d.showModal();
  });
}
export const frage = (titel, text, ja, gefahr = false) => fenster(f => [h("h2", {}, titel), h("p", { className: "leise" }, text), h("div", { className: "unten" },
  h("button", { className: "neben", onclick: () => f(false) }, "Abbrechen"), h("button", { className: gefahr ? "neben weg" : "haupt", onclick: () => f(true) }, ja))]);
export const menue = (titel, punkte) => fenster(f => [h("h2", {}, titel), ...punkte.filter(Boolean).map(([sym, t, u, tun]) => { const b = wahl(sym, t, u, () => { f(); tun(); }); b.classList.toggle("loescht", sym === "tonne"); return b; })]);

/** Zahl in deutscher Schreibweise, sonst null. */
export const zahl = t => /^\s*\d+([.,]\d+)?\s*$/.test(t) ? +t.replace(",", ".") : null;

// --- Dateien ---
export function waehlen(accept, capture = false, multiple = false) {
  return new Promise(ja => {
    const e = h("input", { type: "file", accept, multiple, hidden: true, onchange: () => { ja([...e.files]); e.remove(); }, oncancel: () => { ja([]); e.remove(); } });
    if (capture) e.setAttribute("capture", "environment");
    document.body.append(e);
    e.click();
  });
}

/** Bild aufnehmen: aufrecht gedreht, verkleinert, ohne Aufnahmeort. */
export async function bildLesen(datei, max, guete, png = false) {
  let b;
  try { b = await createImageBitmap(datei); } catch { throw new Error(datei.name?.toLowerCase().endsWith(".pdf") ? "PDF geht hier nicht. Öffne es am Rechner in BuildWatch und nimm das Projekt mit." : "Das Bild lässt sich nicht lesen."); }
  const f = Math.min(1, max / Math.max(b.width, b.height)), w = Math.max(2, Math.round(b.width * f)), hh = Math.max(2, Math.round(b.height * f));
  const c = new OffscreenCanvas(w, hh), x = c.getContext("2d");
  x.fillStyle = "#fff"; x.fillRect(0, 0, w, hh); x.imageSmoothingQuality = "high"; x.drawImage(b, 0, 0, w, hh);
  b.close();
  return { ...(await alsBild(c, guete, png)), width: w, height: hh };
}
export async function alsBild(c, guete = .92, png = false) {
  const blob = await c.convertToBlob(png ? { type: "image/png" } : { type: "image/jpeg", quality: guete });
  return { daten: new Uint8Array(await blob.arrayBuffer()), ext: png ? "png" : "jpg" };
}

// --- Android: `Geraet` stellt app/android bereit. Im Browser wird stattdessen heruntergeladen. ---
const G = globalThis.Geraet;
export const amGeraet = !!G;
/** Ist die Ortung am Gerät eingeschaltet? */
export const ortungAn = () => G?.ortungAn ? G.ortungAn() : true;
export async function weitergeben(blob, name, art) {
  if (!G) {
    const a = h("a", { href: URL.createObjectURL(blob), download: name });
    a.click();
    setTimeout(() => URL.revokeObjectURL(a.href), 60000);
    return;
  }
  const b = new Uint8Array(await blob.arrayBuffer()), teil = 3 << 17;
  G.beginnen(name);
  for (let i = 0; i < b.length; i += teil) {
    let s = "";
    for (let j = i; j < Math.min(i + teil, b.length); j += 8192) s += String.fromCharCode(...b.subarray(j, Math.min(j + 8192, i + teil, b.length)));
    if (!G.teil(btoa(s))) throw new Error("Auf dem Gerät ist nicht genug Platz.");
  }
  art === "sichern" ? G.sichern() : G.teilen();
}
/** Update der App, Antworten kommen über `vomGeraet`. null: nicht in der App. */
export const update = G?.updateSuchen ? { suchen: () => G.updateSuchen(), installieren: () => G.updateInstallieren() } : null;
export const eingang = () => G?.eingang() || "";

/** Abruf über die App, damit Kartenbilder gespeichert werden dürfen und die Kennung stimmt. */
export async function netz(url, signal) {
  let r;
  try { r = await fetch(`netz?u=${encodeURIComponent(url)}`, { signal }); } catch (e) { if (e.name === "AbortError") throw e; throw new Error("Keine Verbindung zum Kartendienst."); }
  const g = r.headers.get("X-Grund"); // Art des Fehlers, so wie Android ihn nennt
  if (!r.ok) throw new Error(r.status === 504 ? `Keine Verbindung zum Kartendienst${g ? ` (${g})` : ""}.` : `Der Kartendienst meldet Fehler ${r.status}.`);
  return r;
}
