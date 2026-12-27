// Plan bearbeiten: zoomen, Notizen setzen, Gebäude und Zonen zeichnen
import D from "./daten.js";
import * as m from "./model.js";
import * as r from "./render.js";
import * as speicher from "./speicher.js";
import { karte } from "./karte.js";
import { $, h, icon, knopf, wahl, feld, fenster, frage, meldung, zahl, waehlen, bildLesen, alsBild, amGeraet, tausche } from "./teile.js";

const WERKZEUG = [["zeiger", "Auswahl"], ["notiz", "Notiz"], ["zone", "Zone"], ["gebaeude", "Gebäude"], ["hindernis", "Hindernis"], ["leuchte", "Leuchte"]];
const UNTER = { zone: [["watch", "Überwachung"], ["private", "Privat"]], hindernis: [["object", "Gegenstand"], ["tree", "Baum"], ["wall", "Wand"], ["glass", "Glas"], ["hedge", "Hecke"]] };
const LINIE = ["wall", "glass", "hedge"], WEG = ["notes", "obstacles", "zones"];
const HINWEIS = { notiz: "Tippe auf die Stelle für die Notiz", building: "Tippe die Ecken des Gebäudes an", watch: "Tippe die Ecken der Überwachungszone an", private: "Tippe die Ecken des Bereichs an, der nicht aufgenommen werden darf",
  object: "Tippe die Ecken des Gegenstands an", tree: "Tippe auf den Stamm", wall: "Tippe die Punkte der Wand an", glass: "Tippe die Punkte der Glasfläche an", hedge: "Tippe die Punkte der Hecke an", leuchte: "Tippe auf die Stelle der Leuchte",
  messen: "Tippe Anfang und Ende der Strecke an", massstab: "Tippe Anfang und Ende einer Strecke an, deren Länge du kennst" };

/** Was das Werkzeug zeichnet: Art des Hindernisses oder der Zone, sonst null. */
const art = () => S.werkzeug === "gebaeude" ? "building" : S.unter[S.werkzeug] ?? null;
const mitEcken = () => art() && art() !== "tree";
const mindestens = () => LINIE.includes(art()) ? 2 : 3;
const beweglich = (t, e) => WEG.includes(t) || (t === "devices" && e.type === "lamp"); // Kameras und Technik plant das Programm
let S = null; // offener Plan: alles, was zur Sitzung gehört
const blatt = () => S?.p.sheets[S.nr];
const gewaehlt = () => blatt() && S.auswahl ? m.finde(blatt(), S.auswahl) : [null, null];
export const offenerSatz = id => S?.satz.id === id ? S.satz : null;

export function oeffnen(satz, dateien, rufe) {
  const cv = h("canvas", { "aria-label": "Plan. Pfeiltasten verschieben, Plus und Minus zoomen. Beim Zeichnen bewegen die Pfeiltasten das Fadenkreuz, Eingabe setzt den Punkt", role: "application", tabIndex: 0 });
  S = { satz, p: satz.projekt, dateien, rufe, nr: 0, geschoss: "", auswahl: null, werkzeug: "zeiger", punkte: [], ziel: null, strecke: null, liste: false, unter: { zone: "watch", hindernis: "object" }, baum: null, cv, c: cv.getContext("2d"),
    k: 1, x: 0, y: 0, w: 1, h: 1, dpr: 1, bilder: new Map(), urls: new Map(), vor: [], nach: [], stand: "", winkel: localStorage.winkel !== "0", neu: new Map(), finger: new Map(), tat: null };
  S.stand = stand();
  const el = S.el = {
    titel: h("button", { type: "button", className: "titel", onclick: plaene }), undo: knopf("undo", "Rückgängig", () => zurueck(S.vor, S.nach)), redo: knopf("redo", "Wiederholen", () => zurueck(S.nach, S.vor)),
    liste: knopf("liste", "Notizen und Elemente", () => { S.liste = !S.liste; waehleElement(null); }),
    flaeche: h("div", { className: "flaeche" }, cv), mass: h("button", { type: "button", className: "mass", onclick: () => waehle("massstab") }),
    messen: knopf("messen", "Strecke messen", () => waehle(S.werkzeug === "messen" ? "zeiger" : "messen")),
    zeichnen: h("div", { className: "zeichnen" }), angaben: h("section", { className: "angaben", "aria-label": "Angaben" }), anfang: h("div", { className: "anfang" }),
    werkzeug: h("nav", { className: "werkzeug", "aria-label": "Werkzeuge" }, WERKZEUG.map(([w, name]) => h("button", { type: "button", onclick: () => waehle(w) }, icon(w), name))),
  };
  const zoom = f => { zoome(f, S.w / 2, S.h / 2); massstab(); zeichne(); };
  el.schritte = h("div", { className: "schritte" }, el.undo, el.redo);
  el.schweb = h("div", { className: "schweb" }, el.messen, knopf("plus", "Näher heran", () => zoom(1.5)), knopf("minus", "Weiter weg", () => zoom(1 / 1.5)), knopf("ganz", "Ganzen Plan zeigen", () => { einpassen(); male(); }));
  el.flaeche.append(el.schritte, el.mass, el.schweb, el.anfang);
  $("#plan").replaceChildren(
    h("div", { className: "leiste" }, knopf("zurueck", "Zu den Projekten", schliessen), el.titel, el.liste, knopf("teilen", "Weitergeben", async () => { await jetztSichern(); S.rufe.ausgeben(S.satz.id, "teilen"); })),
    h("div", { className: "arbeit" }, h("div", { className: "mitte" }, el.flaeche, el.zeichnen), el.angaben, el.werkzeug));
  $("#plan").hidden = false;
  S.beobachter = new ResizeObserver(() => {
    const erst = S.w === 1, w = el.flaeche.clientWidth, hh = el.flaeche.clientHeight;
    if (!w || !hh) return;
    if (S.breite !== innerWidth) { S.x += (w - S.w) / 2; S.y += (hh - S.h) / 2; S.breite = innerWidth; } // gedreht. Sonst bleibt der Plan unter dem Finger liegen
    S.w = w; S.h = hh; S.dpr = Math.min(devicePixelRatio || 1, 3);
    cv.width = w * S.dpr; cv.height = hh * S.dpr;
    if (erst) einpassen(); else if (S.zeig) sichtbar(S.zeig);
    S.zeig = null; zeichne();
  });
  S.beobachter.observe(el.flaeche);
  finger(cv);
  zeigeBlatt(0);
}

// --- Sichern ---
const stand = () => JSON.stringify([S.p.sheets, S.p.photos]);
let uhr = 0;
function sichern() {
  S.satz.geaendert = Date.now();
  clearTimeout(uhr); uhr = setTimeout(jetztSichern, 400);
}
export async function jetztSichern() {
  clearTimeout(uhr); uhr = 0;
  if (!S) return;
  const { satz, neu } = S;
  S.neu = new Map();
  try { await speicher.sichern(satz, neu); }
  catch (e) { for (const [n, d] of neu) if (S && !S.neu.has(n)) S.neu.set(n, d); meldung(e?.name === "QuotaExceededError" ? "Der Speicher ist voll. Gib das Projekt weiter und lösche alte Projekte." : "Sichern fehlgeschlagen. Gib das Projekt jetzt weiter."); }
}
document.addEventListener("visibilitychange", () => { if (document.hidden && S) { fertigTippen(); jetztSichern(); } });

/** Änderung für „Rückgängig“ merken. `neu` false: Angaben nicht neu bauen, sonst ginge der Tipp verloren, der das Feld verlassen hat. */
function festhalten(neu = true) {
  const s = stand();
  if (s === S.stand) return;
  S.vor.push(S.stand); S.nach = []; S.stand = s;
  if (S.vor.length > 60) S.vor.shift();
  sichern(); kopf(); zeichnen();
  if (neu) angaben();
}
function zurueck(von, nach) {
  if (S.punkte.length && von === S.vor) { S.punkte.pop(); return zeichnen(); }
  if (!von.length) return;
  nach.push(S.stand); S.stand = von.pop();
  const id = blatt()?.id;
  [S.p.sheets, S.p.photos] = JSON.parse(S.stand);
  const nr = S.p.sheets.findIndex(s => s.id === id);
  if (!gewaehlt()[1]) S.auswahl = null;
  sichern();
  nr < 0 ? zeigeBlatt(Math.max(0, S.p.sheets.length - 1)) : (S.nr = nr, alles());
}
const fertigTippen = () => { const a = document.activeElement; if (a?.closest?.(".angaben") && a.matches("input, textarea, select")) a.blur(); };

async function schliessen() {
  fertigTippen(); leereNotizWeg();
  S.beobachter.disconnect();
  await jetztSichern();
  for (const u of S.urls.values()) URL.revokeObjectURL(u);
  for (const b of S.bilder.values()) b.close?.();
  const { zu } = S.rufe;
  S = null;
  $("#plan").replaceChildren();
  zu();
}

export function zurueckImPlan() {
  if (S.punkte.length) { S.punkte = []; S.strecke = null; zeichnen(); }
  else if (S.werkzeug !== "zeiger") waehle("zeiger");
  else if (S.auswahl || S.liste) waehleElement(null);
  else schliessen();
}

// --- Pläne ---
async function zeigeBlatt(nr) {
  leereNotizWeg();
  Object.assign(S, { nr, auswahl: null, punkte: [], strecke: null, geschoss: "" });
  alles();
  const s = blatt();
  if (!s) return;
  einpassen(); zeichne();
  const pfad = m.bildPfad(s), daten = S.dateien.get(pfad), sitz = S;
  if (!daten || S.bilder.has(pfad)) return;
  S.bilder.set(pfad, {});
  try {
    const f = Math.min(1, 4096 / Math.max(s.width, s.height, 1)), b = await createImageBitmap(new Blob([daten]), f < 1 ? { resizeWidth: Math.round(s.width * f), resizeHeight: Math.round(s.height * f), resizeQuality: "high" } : {});
    if (S !== sitz) return b.close();
    if (!s.width || !s.height) { s.width = b.width; s.height = b.height; einpassen(); }
    S.bilder.set(pfad, b); zeichne();
  } catch { S.bilder.delete(pfad); meldung("Das Planbild lässt sich nicht anzeigen."); }
}
function dazu(s, daten) {
  if (daten) { S.dateien.set(m.bildPfad(s), daten); S.neu.set(m.bildPfad(s), daten); }
  S.p.sheets.push(s);
  festhalten();
  zeigeBlatt(S.p.sheets.length - 1);
}
async function ausKarte() {
  await jetztSichern();
  const sitz = S, e = await karte(S.p.address);
  if (!e || S !== sitz) return;
  if (!S.p.address) S.p.address = e.anschrift;
  dazu(e.blatt, e.daten);
  const n = e.blatt.obstacles.length;
  meldung(e.ohne || (n ? `Maßstab aus der Karte übernommen, ${n} Gebäude eingezeichnet.` : "Maßstab aus der Karte übernommen. Gebäudeumrisse gibt es hier keine."));
}
async function ausBild(kamera) {
  const sitz = S, [d] = await waehlen("image/*", kamera);
  if (!d || S !== sitz) return;
  try {
    const b = await bildLesen(d, 4000, .92, d.type === "image/png" && d.size < 6e6);
    if (S !== sitz) return;
    dazu(m.neuerPlan({ name: kamera ? "Grundriss" : d.name.replace(/\.\w+$/, "") || "Plan", image_ext: b.ext, width: b.width, height: b.height }), b.daten);
    waehle("massstab");
  } catch (e) { meldung(e.message); }
}
async function leeresBlatt() { // 60 × 40 m, Kästchen 1 m
  const sitz = S, w = 3000, hh = 2000, o = new OffscreenCanvas(w, hh), x = o.getContext("2d");
  x.fillStyle = "#fff"; x.fillRect(0, 0, w, hh);
  for (let i = 0; i <= w; i += 50) { x.fillStyle = i % 250 ? "#E3E9ED" : "#BCC9D1"; x.fillRect(i - 1, 0, 2, hh); if (i <= hh) x.fillRect(0, i - 1, w, 2); }
  const b = await alsBild(o, 1, true);
  if (S === sitz) dazu(m.neuerPlan({ name: "Skizze", image_ext: b.ext, width: w, height: hh, m_per_px: .02, scale_source: "Kästchen 1 m" }), b.daten);
}
const quellen = zu => [
  wahl("karte", "Karte", "Haus suchen, Maßstab und Gebäude kommen mit", () => { zu(); ausKarte(); }),
  wahl("kamera", "Grundriss fotografieren", "Möglichst gerade von oben", () => { zu(); ausBild(true); }),
  wahl("bild", "Bild laden", "Grundriss oder Bildschirmfoto von diesem Gerät", () => { zu(); ausBild(false); }),
  wahl("blatt", "Leeres Blatt", "Kariert, ein Kästchen ist ein Meter", () => { zu(); leeresBlatt(); })];

function plaene() {
  const s = blatt();
  fenster(f => {
    const zeile = (an, sym, t, u, tun) => { const b = wahl(sym, t, u, () => { f(); tun(); }); b.classList.toggle("an", an); if (an) b.ariaCurrent = "true"; return b; };
    return [h("h2", {}, S.p.name),
      ...S.p.sheets.map((x, i) => zeile(i === S.nr, "karte", x.name, x.m_per_px ? "" : "Maßstab fehlt", () => zeigeBlatt(i))),
      s && h("h2", { style: "margin-top:16px" }, "Geschoss"),
      ...(s ? [["", s.ground], ...s.floors.map(g => [g.id, g.name])].map(([id, name]) => zeile(id === S.geschoss, "ebenen", name, "", () => { waehleElement(null); S.geschoss = id; S.punkte = []; alles(); })) : []),
      h("div", { className: "dazu" },
        h("button", { className: "neben", onclick: () => { f(); fenster(g => [h("h2", {}, "Plan hinzufügen"), ...quellen(g)]); } }, "Plan hinzufügen"),
        s && h("button", { className: "neben", onclick: () => { f(); neuesGeschoss(s); } }, "Geschoss hinzufügen"),
        h("button", { className: "neben", onclick: () => { f(); projektdaten(); } }, "Projektdaten"))].filter(Boolean);
  });
}
const neuesGeschoss = s => fenster(f => [h("h2", {}, "Geschoss hinzufügen"), ...D.geschosse.filter(g => !s.floors.some(x => x.name === g.name)).map(g =>
  wahl("ebenen", g.name, `Fußboden ${r.meter(Math.abs(g.base), 2)} ${g.base < 0 ? "unter" : "über"} Gelände`, () => { f(); const n = { ...g, id: m.neueId() }; s.floors.push(n); waehleElement(null); S.geschoss = n.id; festhalten(); alles(); }))]);
function projektdaten() {
  const e = [["name", "Name"], ["customer", "Kunde"], ["address", "Anschrift"]].map(([k, t]) => [k, t, h("input", { value: S.p[k] ?? "", maxLength: 300, required: k === "name" })]);
  fenster(f => h("form", { onsubmit: v => { v.preventDefault(); for (const [k, , i] of e) S.p[k] = i.value.trim() || (k === "name" ? S.p.name : ""); sichern(); kopf(); f(); } }, h("h2", {}, "Projektdaten"), ...e.map(([, t, i]) => feld(t, i)),
    h("div", { className: "unten" }, h("button", { className: "haupt" }, "Übernehmen"))));
}

// --- Ansicht ---
const u = () => 1 / S.k;
const zuBild = ([a, b]) => [(a - S.x) / S.k, (b - S.y) / S.k];
function einpassen() {
  const s = blatt();
  if (!s?.width) return;
  S.k = Math.min((S.w - 16) / s.width, (S.h - 16) / s.height); if (S.k <= 0) S.k = .01;
  S.ruck = null; S.x = (S.w - s.width * S.k) / 2; S.y = (S.h - s.height * S.k) / 2;
  massstab();
}
function zoome(f, a, b) {
  const [x, y] = zuBild([a, b]);
  S.ruck = null;
  S.k = Math.max(.02, Math.min(S.k * f, 40)); S.x = a - x * S.k; S.y = b - y * S.k;
}
function sichtbar(e) { // Element in den freien Teil der Fläche rücken
  const q = e.points ? m.beschriftung(e.points) : [e.x, e.y], a = q[0] * S.k + S.x, b = q[1] * S.k + S.y;
  const quer = a < 40 || a > S.w - 40, hoch = b < 60 || b > S.h - 40;
  if (quer || hoch) {
    const [x, y] = [quer ? S.w / 2 - a : 0, hoch ? S.h / 2 - b : 0], [vx, vy] = S.ruck ?? [0, 0];
    S.x += x; S.y += y; S.ruck = [vx + x, vy + y]; // beim Schließen der Angaben geht es zurück
  }
}
let bild = 0;
export function zeichne() { bild ||= requestAnimationFrame(() => { bild = 0; if (S) male(); }); }
function male() {
  const { c, dpr, cv } = S, s = blatt();
  c.setTransform(1, 0, 0, 1, 0, 0); c.fillStyle = getComputedStyle(document.documentElement).getPropertyValue("--desk"); c.fillRect(0, 0, cv.width, cv.height);
  if (!s) return;
  const b = S.bilder.get(m.bildPfad(s)), nr = new Map(m.notizen(S.p).map(n => [n.id, n.nr]));
  const szene = (k, x, y) => {
    c.setTransform(dpr * k, 0, 0, dpr * k, dpr * x, dpr * y);
    r.plan(c, { projekt: S.p, blatt: s, bild: b?.width ? b : null, geschoss: S.geschoss, auswahl: S.auswahl, nr, u: 1 / k });
    entwurf(c, 1 / k, s);
  };
  szene(S.k, S.x, S.y);
  if (S.ziel) lupe(c, dpr, szene);
  c.setTransform(1, 0, 0, 1, 0, 0);
}
function entwurf(c, e, s) {
  const pts = [...S.punkte, ...(S.ziel ? [S.ziel.q] : [])], strecke = S.strecke ?? (["messen", "massstab"].includes(S.werkzeug) ? pts : null);
  const l = strecke ?? pts;
  if (!l.length || (!mitEcken() && !strecke)) return;
  c.save(); c.lineJoin = c.lineCap = "round"; c.strokeStyle = r.MARKE; c.lineWidth = 2.6 * e;
  c.beginPath(); l.forEach(([x, y], i) => i ? c.lineTo(x, y) : c.moveTo(x, y));
  if (!strecke && l.length > 2 && mindestens() > 2) { c.globalAlpha = .14; c.fillStyle = r.MARKE; c.fill(); c.globalAlpha = 1; }
  c.stroke();
  l.forEach(([x, y], i) => { c.beginPath(); c.arc(x, y, (i || strecke ? 5 : 8) * e, 0, 7); c.fillStyle = i || strecke ? r.MARKE : "#fff"; c.fill(); c.stroke(); });
  c.restore();
  r.kantenmasse(c, e, l, s.m_per_px, false);
}
function lupe(c, dpr, szene) { // zeigt neben dem Finger, was er verdeckt
  const [a, b] = S.ziel.finger, rad = 56, x = Math.max(rad + 6, Math.min(a, S.w - rad - 6)), y = b > 2 * rad + 50 ? b - rad - 44 : b + rad + 60, k = S.k * 2, [q, t] = S.ziel.q;
  c.save(); c.setTransform(dpr, 0, 0, dpr, 0, 0);
  c.beginPath(); c.arc(x, y, rad, 0, 7); c.fillStyle = "#DCE3E8"; c.fill(); c.clip();
  szene(k, x - q * k, y - t * k);
  c.setTransform(dpr, 0, 0, dpr, 0, 0);
  c.strokeStyle = r.MARKE; c.lineWidth = 1.5; c.beginPath(); c.moveTo(x - 14, y); c.lineTo(x + 14, y); c.moveTo(x, y - 14); c.lineTo(x, y + 14); c.stroke();
  c.restore(); c.save(); c.setTransform(dpr, 0, 0, dpr, 0, 0);
  c.beginPath(); c.arc(x, y, rad, 0, 7); c.strokeStyle = r.TINTE; c.lineWidth = 2; c.stroke(); c.restore();
}

// --- Bedienleisten ---
function alles() { kopf(); zeichnen(); angaben(); }
function kopf() {
  const s = blatt(), el = S.el;
  const unter = s ? (s.floors.length ? `${m.geschossName(s, S.geschoss)} · ` : "") + s.name : "Noch kein Plan";
  el.titel.setAttribute("aria-description", "Pläne, Geschosse und Projektdaten");
  el.titel.replaceChildren(h("span", { className: "text" }, h("strong", {}, S.p.name), h("span", {}, unter)), icon("runter"));
  el.undo.disabled = !S.vor.length && !S.punkte.length; el.redo.disabled = !S.nach.length;
  el.anfang.hidden = !!s;
  if (!s && !el.anfang.childElementCount) el.anfang.append(h("h2", {}, "Worauf möchtest du zeichnen?"), ...quellen(() => {}));
  for (const e of [el.werkzeug, el.schweb, el.schritte]) e.hidden = !s;
}
function zeichnen() {
  const el = S.el, w = S.werkzeug, s = blatt(), n = S.punkte.length;
  [...el.werkzeug.children].forEach((b, i) => { const an = WERKZEUG[i][0] === w; b.classList.toggle("an", an); b.ariaPressed = String(an); });
  el.messen.classList.toggle("an", w === "messen"); el.messen.ariaPressed = String(w === "messen");
  el.zeichnen.hidden = !s || w === "zeiger";
  const l = S.strecke && s.m_per_px ? r.meter(m.abstand(...S.strecke) * s.m_per_px) : "";
  const arten = !n && UNTER[w] && h("div", { className: "arten", role: "group", "aria-label": "Art" }, UNTER[w].map(([k, name]) =>
    h("button", { type: "button", className: S.unter[w] === k ? "an" : "", ariaPressed: String(S.unter[w] === k), onclick: () => { S.unter[w] = k; zeichnen(); } }, name)));
  if (!mitEcken()) tausche(el.zeichnen, [arten, knopf("zu", "Beenden", () => waehle("zeiger")), h("span", { className: "voll", role: "status" }, l || HINWEIS[art() ?? w] || "")]);
  else {
    const winkel = knopf("winkel", "Rechte Winkel halten", () => { S.winkel = !S.winkel; localStorage.winkel = S.winkel ? "1" : "0"; zeichnen(); });
    winkel.classList.toggle("an", S.winkel); winkel.ariaPressed = String(S.winkel);
    const fl = n > 2 && mindestens() > 2 && s.m_per_px ? r.quadrat(m.flaeche(S.punkte) * s.m_per_px ** 2) : "";
    tausche(el.zeichnen, [arten, knopf("zu", n ? "Verwerfen" : "Beenden", () => { if (n) { S.punkte = []; zeichnen(); } else waehle("zeiger"); }), h("span", { className: "voll", role: "status" }, n ? `${n} ${mindestens() > 2 ? n === 1 ? "Ecke" : "Ecken" : n === 1 ? "Punkt" : "Punkte"}` : HINWEIS[art()], fl && h("br"), fl),
      winkel, n > 0 && knopf("undo", "Letzte Ecke zurück", () => { S.punkte.pop(); zeichnen(); }), n > 0 && h("button", { type: "button", className: "haupt", disabled: n < mindestens(), onclick: () => abschliessen() }, "Fertig")]);
  }
  el.undo.disabled = !S.vor.length && !n;
  massstab(); zeichne();
}
function massstab() {
  const b = S.el.mass, s = blatt();
  b.hidden = !s || S.werkzeug === "massstab";
  if (!s) return;
  b.classList.toggle("fehlt", !s.m_per_px);
  if (!s.m_per_px) return b.replaceChildren("Maßstab festlegen");
  const [l, t] = r.massstab(96, s.m_per_px / S.k);
  b.ariaLabel = `Maßstab, Balken ${t}. Neu festlegen`;
  b.replaceChildren(t, h("i", { style: `width:${l}px` }));
}
function waehle(w) {
  if (!blatt()) return;
  waehleElement(null);
  Object.assign(S, { werkzeug: w, punkte: [], strecke: null, liste: false });
  alles();
}
function waehleElement(id, neu = false) {
  fertigTippen();
  if (S.auswahl !== id) leereNotizWeg();
  S.auswahl = id;
  if (id) S.liste = false;
  else if (S.ruck) { S.x -= S.ruck[0]; S.y -= S.ruck[1]; S.ruck = null; }
  const drin = S.el.angaben.contains(document.activeElement);
  angaben(neu); zeichne();
  if (drin && S.el.angaben.hidden) S.cv.focus({ preventScroll: true });
}
function leereNotizWeg() {
  const [t, e] = gewaehlt();
  if (t !== "notes" || e.text.trim()) return;
  if (S.p.photos.some(f => f.note === e.id)) e.text = "Foto";
  else m.entferne(blatt(), e.id);
  festhalten();
}

// --- Angaben zum gewählten Element ---
function angaben(neu = false) {
  const el = S.el.angaben, [t, e] = gewaehlt();
  if (S.liste) { el.hidden = false; tausche(el, uebersicht()); return; }
  if (!e) { el.hidden = true; el.replaceChildren(); return; }
  const oben = el.dataset.id === e.id ? el.scrollTop : 0;
  if (el.hidden || neu) S.zeig = e;
  const eingabe = (k, i) => { i.value = e[k] ?? ""; i.oninput = () => { e[k] = i.value; if (t === "notes" && e.numbered) el.querySelector("h2").textContent = notizTitel(e); zeichne(); sichern(); }; i.onchange = () => { e[k] = i.value.trim(); fotoText(e); festhalten(false); }; return i; };
  const inhalt = [], titel = (x, extra) => inhalt.push(h("div", { className: "kopf" }, h("h2", {}, x), knopf("zu", "Schließen", () => waehleElement(null))), extra && h("p", { className: "leise" }, extra));
  const mpp = blatt().m_per_px;
  if (t === "notes") {
    titel(e.numbered ? notizTitel(e) : "Beschriftung");
    inhalt.push(eingabe("text", h("textarea", { "aria-label": "Text der Notiz", placeholder: "Was ist hier wichtig?" })));
    if (e.numbered) inhalt.push(fotos(f => f.note === e.id, { note: e.id }));
  } else if (t === "devices") {
    titel(e.name || "Gerät", [D.geraete[e.type]?.name ?? "Unbekanntes Gerät", e.product].filter(Boolean).join(" · "));
    if (e.type === "lamp") inhalt.push(feld("Name", eingabe("name", h("input", { maxLength: 80 }))), meterfeld("Leuchtet wie weit, in m", e.range_m ?? D.leuchte.vorgabe.range_m, .5, 500, v => { e.range_m = v; }),
      meterfeld("Höhe in m", e.height ?? D.leuchte.vorgabe.height, .1, 200, v => { e.height = v; }));
    inhalt.push(feld("Notiz", eingabe("note", h("textarea", { placeholder: "Was ist hier wichtig?" }))), fotos(f => f.device === e.id, { device: e.id }));
  } else if (t === "obstacles") {
    titel(D.hindernisse[e.kind]?.name ?? "Hindernis", m.istBaum(e) || !mpp ? "" : e.solid || e.kind === "area" ? r.groesse(e, mpp) : r.meter(m.laenge(e) * mpp, 1));
    if (e.kind !== "area") {
      const baum = m.istBaum(e), merken = () => { if (baum) S.baum = { r: mpp && m.krone(e) * mpp, height: e.height }; };
      inhalt.push(meterfeld("Höhe in m", e.height, .1, 200, v => { e.height = v; merken(); }));
      if (baum && mpp) inhalt.push(meterfeld("Durchmesser der Krone in m", 2 * m.krone(e) * mpp, .5, 50, v => { e.points = m.ring(m.stamm(e), v / 2 / mpp); merken(); }));
      else if (baum) inhalt.push(h("p", { className: "leise" }, "Für den Durchmesser der Krone fehlt der Maßstab."));
    }
    inhalt.push(feld("Name", eingabe("name", h("input", { maxLength: 80 }))));
  } else if (t === "zones") {
    titel(e.kind === "watch" ? "Überwachungszone" : "Privatbereich", r.groesse(e, mpp));
    inhalt.push(feld("Name", eingabe("name", h("input", { maxLength: 80 }))));
    if (e.kind === "watch") {
      const lv = r.stufen(S.p), hinweis = h("p", { className: "leise", style: "margin-top:4px" }), l = Math.min(e.level ?? 1, lv.length - 1);
      const w = h("select", { onchange: () => { e.level = +w.value; e.need = null; festhalten(); } }, lv.map((v, i) => h("option", { value: i, selected: i === l }, `${v.name} (${String(v.px_m).replace(".", ",")} px/m)`)));
      hinweis.textContent = lv[l].hinweis;
      inhalt.push(feld("Was soll erkennbar sein?", w), hinweis);
    } else inhalt.push(h("label", { className: "haken" }, h("input", { type: "checkbox", checked: !!e.masked, onchange: v => { e.masked = v.target.checked; festhalten(); } }), "In den Kameras maskieren"));
  } else titel(e.name || "Kabel", mpp ? r.meter(m.laenge(e) * mpp, 1) : "");
  if (beweglich(t, e)) inhalt.push(h("div", { className: "unten" }, h("button", { type: "button", className: "weg", onclick: () => {
    m.entferne(blatt(), e.id); S.p.photos = S.p.photos.filter(f => f.note !== e.id && f.device !== e.id); S.auswahl = null; festhalten(); angaben(); zeichne(); meldung("Gelöscht. Mit Rückgängig holst du es zurück.");
  } }, "Löschen"), (t === "devices" || e.kind === "tree") && h("button", { type: "button", className: "neben", onclick: () => { if (t !== "devices") S.unter.hindernis = "tree"; waehle(t === "devices" ? "leuchte" : "hindernis"); } }, t === "devices" ? "Weitere Leuchte" : "Weiterer Baum")));
  el.hidden = false; el.dataset.id = e.id;
  tausche(el, inhalt); el.scrollTop = oben;
  if (neu && t === "notes") el.querySelector("textarea").focus();
  else if (neu && document.activeElement === document.body) { const k = el.querySelector("h2"); k.tabIndex = -1; k.focus({ preventScroll: true }); }
}
/** Zahl in Metern mit Knöpfen für halbe Meter. */
function meterfeld(name, wert, min, max, setzen) {
  const zeige = v => r.meter(v).replace(" m", ""), i = h("input", { inputMode: "decimal", value: zeige(wert), "aria-label": name });
  const setze = v => {
    if (v == null || !(v >= min && v <= max)) { i.value = zeige(wert); return meldung(`Der Wert muss zwischen ${String(min).replace(".", ",")} und ${max} m liegen.`); }
    wert = Math.round(v * 100) / 100; setzen(wert); i.value = zeige(wert); festhalten(false); zeichne();
  };
  i.onchange = () => setze(zahl(i.value));
  // kein <label>: Ein Tipp auf den Namen würde den ersten Knopf drücken
  return h("div", { className: "feld" }, h("span", {}, name), h("div", { className: "schritt" }, h("button", { type: "button", "aria-label": `${name}: weniger`, onclick: () => setze(Math.max(min, wert - .5)) }, "−"), i, h("button", { type: "button", "aria-label": `${name}: mehr`, onclick: () => setze(Math.min(max, wert + .5)) }, "+")));
}
const notizTitel = e => `Notiz ${m.notizen(S.p).find(n => n.id === e.id)?.nr ?? ""}`.trim();
/** Fotos tragen den Text ihrer Notiz als Beschriftung, so stehen sie auch in den Dokumenten richtig. */
function fotoText(e) { for (const f of S.p.photos) if (f.note === e.id) f.caption = e.text.trim(); }

function fotos(welche, bezug) {
  const neu = async kamera => {
    const sitz = S, note = bezug.note && m.finde(blatt(), bezug.note)[1], dateien = await waehlen("image/*", kamera, !kamera);
    for (const d of dateien) {
      try {
        const b = await bildLesen(d, 2000, .88);
        if (S !== sitz) return;
        const f = { id: m.neueId(), device: "", kind: "ort", caption: note?.text.trim() ?? "", image_ext: b.ext, ...bezug };
        S.dateien.set(m.fotoPfad(f), b.daten); S.neu.set(m.fotoPfad(f), b.daten); S.p.photos.push(f);
      } catch (e) { meldung(e.message); }
    }
    if (dateien.length && S === sitz) festhalten();
  };
  return h("div", { className: "fotos" }, S.p.photos.filter(welche).map((f, i) => h("button", { type: "button", "aria-label": `Foto ${i + 1} ansehen`, onclick: () => gross(f) }, h("img", { src: adresse(f), alt: "" }))),
    h("button", { type: "button", className: "neu", onclick: () => neu(true) }, icon("kamera"), "Aufnehmen"), h("button", { type: "button", className: "neu", onclick: () => neu(false) }, icon("bild"), "Laden"));
}
function adresse(f) {
  const n = m.fotoPfad(f);
  if (!S.urls.has(n)) S.urls.set(n, URL.createObjectURL(new Blob([S.dateien.get(n) ?? new Uint8Array()])));
  return S.urls.get(n);
}
const gross = f => fenster(zu => [h("img", { src: adresse(f), alt: f.caption }), h("div", { className: "unten" }, h("button", { className: "weg", onclick: () => { zu(); S.p.photos = S.p.photos.filter(x => x.id !== f.id); festhalten(); meldung("Foto gelöscht. Mit Rückgängig holst du es zurück."); } }, "Löschen"), h("button", { className: "neben", onclick: () => zu() }, "Schließen"))], "bild");

function uebersicht() {
  const s = blatt(), l = m.notizen(S.p), lv = r.stufen(S.p);
  const geh = (plan, e) => { const nr = S.p.sheets.indexOf(plan); if (nr !== S.nr) zeigeBlatt(nr); S.geschoss = e.floor ?? ""; S.werkzeug = "zeiger"; S.liste = false; waehleElement(e.id); alles(); sichtbar(e); zeichne(); };
  const zeile = (vorn, titel, unten, tun) => h("button", { type: "button", className: "eintrag", onclick: tun }, vorn, h("span", {}, titel, unten && h("span", { className: "leise", style: "display:block" }, unten)));
  const farbe = f => h("span", { className: "farbe", style: `background:${f}` });
  const ort = (plan, e) => [S.p.sheets.length > 1 && plan.name, plan.floors.length && m.geschossName(plan, e.floor)].filter(Boolean).join(", ");
  const frei = S.p.photos.filter(f => !f.note && !f.device);
  return [h("div", { className: "kopf" }, h("h2", {}, "Notizen"), knopf("zu", "Schließen", () => { S.liste = false; angaben(); })),
    ...l.map(n => { const e = n.geraet ?? m.finde(n.plan, n.id)[1], a = S.p.photos.filter(f => f.note === e.id || (n.geraet && f.device === e.id)).length;
      return zeile(h("span", { className: "nr" }, String(n.nr)), n.text, [n.geraet?.name, ort(n.plan, e), a && `${a} ${a === 1 ? "Foto" : "Fotos"}`].filter(Boolean).join(" · "), () => geh(n.plan, e)); }),
    !l.length && h("p", { className: "leise" }, "Noch keine Notizen."),
    frei.length && h("h2", { style: "margin-top:16px" }, "Weitere Fotos"),
    frei.length && h("div", { className: "fotos" }, frei.map(f => h("button", { type: "button", "aria-label": f.caption || "Foto ansehen", onclick: () => gross(f) }, h("img", { src: adresse(f), alt: "" })))),
    s && h("h2", { style: "margin-top:16px" }, "Eingezeichnet"),
    ...(s ? s.zones.map(z => zeile(farbe(z.kind === "watch" ? lv[Math.min(z.level ?? 1, lv.length - 1)].farbe : "#5A6670"), z.name || "Zone", [z.kind === "watch" ? lv[Math.min(z.level ?? 1, lv.length - 1)].name : "Privatbereich", r.groesse(z, s.m_per_px)].filter(Boolean).join(" · "), () => geh(s, z))) : []),
    ...(s ? s.obstacles.filter(o => o.kind === "building").map((o, i) => zeile(farbe(r.HIND.building), o.name || `Gebäude ${i + 1}`, [r.groesse(o, s.m_per_px), `${r.meter(o.height, 1)} hoch`].filter(Boolean).join(" · "), () => geh(s, o))) : []),
    ...(s ? s.obstacles.filter(o => D.hindernisse[o.kind] && !["building", "area"].includes(o.kind)).map((o, _, l) => zeile(farbe(r.HIND[o.kind]), o.name || `${D.hindernisse[o.kind].name} ${l.filter(x => x.kind === o.kind).indexOf(o) + 1}`, [o.name && D.hindernisse[o.kind].name, `${r.meter(o.height, 1)} hoch`].filter(Boolean).join(" · "), () => geh(s, o))) : []),
    ...(s ? s.devices.filter(d => d.type === "lamp").map(d => zeile(farbe(r.LICHT), d.name || "Leuchte", d.name && "Leuchte", () => geh(s, d))) : []),
  ].filter(Boolean);
}

// --- Zeichnen ---
function ziel(q) {
  const s = blatt(), nah = 20 * u();
  if (mitEcken()) {
    let best = null, d = nah;
    const pruefe = p => { const n = m.abstand(p, q); if (n < d) { best = p; d = n; } };
    if (S.punkte.length > 2) pruefe(S.punkte[0]);
    for (const e of [...m.auf(s, "obstacles", S.geschoss), ...m.auf(s, "zones", S.geschoss)]) e.points.forEach(pruefe);
    if (best) return [...best];
    if (S.winkel) q = m.ausrichten(S.punkte, q, 14 * u());
  }
  return q;
}
async function setze(q) {
  const s = blatt(), w = S.werkzeug;
  if (w === "notiz") {
    const n = m.neueNotiz(...q, S.geschoss);
    s.notes.push(n); S.werkzeug = "zeiger"; zeichnen(); waehleElement(n.id, true);
  } else if (w === "leuchte" || art() === "tree") {
    let e;
    if (w === "leuchte") s.devices.push(e = m.neueLeuchte(S.p, ...q, S.geschoss));
    else {
      const rad = s.m_per_px ? (S.baum?.r || D.krone / 2) / s.m_per_px : Math.min(s.width, s.height) * .04; // der nächste Baum wird wie der letzte
      e = m.neuesHindernis("tree", m.ring(q, rad), S.geschoss); e.height = S.baum?.height ?? e.height; s.obstacles.push(e);
    }
    S.werkzeug = "zeiger"; S.auswahl = e.id; S.liste = false; zeichnen(); festhalten(); angaben(true);
  } else if (mitEcken()) {
    if (S.punkte.length > 2 && m.abstand(S.punkte[0], q) < 1e-6) return abschliessen(true);
    if (!S.punkte.length || m.abstand(S.punkte.at(-1), q) > 4 * u()) S.punkte.push(q);
    zeichnen();
  } else if (w === "messen" || w === "massstab") {
    if (S.strecke) S.strecke = null;
    S.punkte.push(q);
    if (S.punkte.length === 2) {
      const [a, b] = S.punkte;
      S.punkte = [];
      if (m.abstand(a, b) > 6 * u()) {
        S.strecke = [a, b];
        if (w === "massstab") return laenge(s, m.abstand(a, b));
        if (!s.m_per_px) { meldung("Lege zuerst den Maßstab fest."); S.strecke = null; }
      }
    }
    zeichnen();
  }
}
async function laenge(s, px) {
  zeichnen();
  const i = h("input", { inputMode: "decimal", placeholder: "z. B. 12,50", required: true, value: s.m_per_px ? (px * s.m_per_px).toFixed(2).replace(".", ",") : "" }), fehler = h("p", { style: "color:var(--bad)", role: "alert" });
  const l = await fenster(f => h("form", { noValidate: true, onsubmit: e => { e.preventDefault(); const v = zahl(i.value); v > 0 && v < 1e5 ? f(v) : (fehler.textContent = "Gib die Länge in Metern an, zum Beispiel 12,50."); } }, h("h2", {}, "Wie lang ist die Strecke?"), feld("Länge in m", i), fehler,
    h("div", { className: "unten" }, h("button", { type: "button", className: "neben", onclick: () => f() }, "Abbrechen"), h("button", { className: "haupt" }, "Übernehmen"))));
  if (!S) return;
  S.strecke = null;
  if (l) { s.m_per_px = l / px; s.scale_source = "Strecke angelegt"; S.werkzeug = "zeiger"; festhalten(); }
  zeichnen();
}
function abschliessen(zu = false) {
  const s = blatt(), p = S.punkte, a = art(), linie = LINIE.includes(a), hindernis = !["watch", "private"].includes(a);
  if (p.length < mindestens()) return;
  if (!linie && m.flaeche(p) < 16 * u() ** 2) return meldung("Die Fläche ist zu klein. Setze die Ecken weiter auseinander.");
  const e = hindernis ? m.neuesHindernis(a, p, S.geschoss, !linie || zu) : m.neueZone(s, a, p, S.geschoss);
  (hindernis ? s.obstacles : s.zones).push(e);
  S.punkte = []; S.werkzeug = "zeiger"; S.auswahl = e.id; S.liste = false;
  festhalten(); angaben(true);
}

function treffer(q) {
  const s = blatt(), g = S.geschoss, nah = 22 * u(), punkt = l => l.filter(e => m.abstand([e.x, e.y], q) < nah).sort((a, b) => m.abstand([a.x, a.y], q) - m.abstand([b.x, b.y], q))[0];
  const text = m.auf(s, "notes", g).filter(n => !n.numbered).find(n => { const x = (q[0] - n.x) * S.k, y = (q[1] - n.y) * S.k, z = (n.text || "Text").split("\n"); return x > -8 && y > -8 && x < 18 + 7 * Math.max(...z.map(t => t.length)) && y < 12 + 17 * z.length; });
  const e = punkt(m.auf(s, "notes", g).filter(n => n.numbered)) ?? punkt(m.auf(s, "devices", g).filter(d => !d.rack)) ?? text;
  if (e) return e;
  const flaechen = [...m.auf(s, "obstacles", g).filter(o => o.solid || o.kind === "area"), ...m.auf(s, "zones", g)].filter(o => o.points.length > 2 && m.innen(q, o.points) && !(o.holes ?? []).some(l => m.innen(q, l)));
  const linien = [...m.auf(s, "obstacles", g).filter(o => !o.solid && o.kind !== "area"), ...m.auf(s, "cables", g)].filter(o => o.points.some((a, i) => { const b = o.points[i + 1] ?? (o.closed ? o.points[0] : null); return b && m.zurStrecke(q, a, b) < 12 * u(); }));
  return linien[0] ?? flaechen.sort((a, b) => m.flaeche(a.points) - m.flaeche(b.points))[0]; // die kleinste liegt obenauf
}
function griff(q) {
  const [t, e] = gewaehlt();
  if (!e?.points || !["obstacles", "zones"].includes(t) || e.points.length > 60 || m.istBaum(e)) return null;
  let best = null, d = 24 * u();
  e.points.forEach((p, i) => { const n = m.abstand(p, q); if (n < d) { d = n; best = { art: "ecke", e, i }; } });
  if (!best) r.mitten(e).forEach((p, i) => { const n = m.abstand(p, q); if (n < 16 * u() && n < d) { d = n; best = { art: "neueEcke", e, i: i + 1 }; } });
  return best;
}
function finger(cv) {
  const lage = e => { const b = cv.getBoundingClientRect(); return [e.clientX - b.left, e.clientY - b.top]; };
  const mitte = () => { const p = [...S.finger.values()]; return { m: [(p[0][0] + p[1][0]) / 2, (p[0][1] + p[1][1]) / 2], d: m.abstand(p[0], p[1]) }; };
  const abbruch = () => { // zweiter Finger: was der erste begonnen hat, gilt nicht
    if (S.tat?.alt) Object.assign(S.tat.e, structuredClone(S.tat.alt));
    S.ziel = null;
  };
  cv.onpointerdown = e => {
    if (!blatt() || S.finger.size > 1) return;
    fertigTippen();
    try { cv.setPointerCapture(e.pointerId); } catch { /* Finger ist schon weg */ }
    const p = lage(e), q = zuBild(p);
    S.finger.set(e.pointerId, p);
    if (S.finger.size === 2) { abbruch(); S.tat = { art: "zwei", ...mitte() }; return zeichne(); }
    if (S.werkzeug !== "zeiger" && e.button !== 1) { S.ziel = { finger: p, q: ziel(q) }; S.tat = { art: "setzen" }; return zeichne(); }
    const g = griff(q), [t, w] = gewaehlt();
    if (g) S.tat = { ...g, start: p, alt: structuredClone({ points: g.e.points }) };
    else if (w && beweglich(t, w) && treffer(q) === w) S.tat = { art: "schieben", e: w, start: p, alt: structuredClone(w.points ? { points: w.points, holes: w.holes ?? [] } : { x: w.x, y: w.y }) };
    else S.tat = { art: "ansicht", start: p, x: S.x, y: S.y };
  };
  cv.onpointermove = e => {
    if (!S?.finger.has(e.pointerId)) return;
    const p = lage(e), t = S.tat;
    S.finger.set(e.pointerId, p);
    if (!t) return;
    if (t.art === "zwei") {
      if (S.finger.size < 2) return;
      const n = mitte();
      S.x += n.m[0] - t.m[0]; S.y += n.m[1] - t.m[1];
      if (t.d > 10) zoome(n.d / t.d, ...n.m);
      Object.assign(t, n); massstab(); return zeichne();
    }
    if (t.art === "setzen") { S.ziel = { finger: p, q: ziel(zuBild(p)) }; return zeichne(); }
    if (!t.los && m.abstand(p, t.start) < 8) return;
    t.los = true;
    const dx = (p[0] - t.start[0]) / S.k, dy = (p[1] - t.start[1]) / S.k, weg = l => l.map(([x, y]) => [x + dx, y + dy]);
    if (t.art === "ansicht") { S.ruck = null; S.x = t.x + p[0] - t.start[0]; S.y = t.y + p[1] - t.start[1]; }
    else if (t.art === "schieben") t.alt.points ? Object.assign(t.e, { points: weg(t.alt.points) }, t.e.holes && { holes: t.alt.holes.map(weg) }) : Object.assign(t.e, { x: t.alt.x + dx, y: t.alt.y + dy });
    else {
      const q = zuBild(p), l = structuredClone(t.alt.points);
      t.art === "ecke" ? l[t.i] = q : l.splice(t.i, 0, q);
      t.e.points = l; S.ziel = { finger: p, q };
    }
    zeichne();
  };
  const ende = (e, gilt) => {
    if (!S?.finger.delete(e.pointerId)) return;
    const t = S.tat, z = S.ziel;
    if (S.finger.size) return; // nach dem Zoomen erst beide Finger heben
    S.tat = S.ziel = null;
    if (!t || t.art === "zwei") return zeichne();
    if (!gilt) { if (t.alt) Object.assign(t.e, t.alt); return zeichne(); }
    if (t.art === "setzen") return void setze(z.q);
    if (!t.los) { const x = treffer(zuBild(t.start)); if (x || !["ecke", "neueEcke"].includes(t.art)) { if (!x || x.id !== S.auswahl) waehleElement(x?.id ?? null); } return zeichne(); }
    if (t.art !== "ansicht") festhalten();
    zeichne();
  };
  cv.onpointerup = e => ende(e, true);
  cv.onmousedown = e => e.preventDefault();
  // Ohne das kämen nach dem Tippen noch Mausklicks. Sie träfen die Angaben, die gerade unter dem Finger aufgegangen sind.
  cv.addEventListener("touchend", e => e.cancelable && e.preventDefault(), { passive: false });
  cv.onpointercancel = e => ende(e, false);
  cv.onkeydown = e => {
    if (!blatt()) return;
    const pfeil = { ArrowLeft: [-1, 0], ArrowRight: [1, 0], ArrowUp: [0, -1], ArrowDown: [0, 1] }[e.key], malt = S.werkzeug !== "zeiger";
    if (pfeil && malt) {
      const weit = e.shiftKey ? 1 : 12, [a, b] = S.ziel?.finger ?? [S.w / 2, S.h / 2];
      const p = [Math.max(0, Math.min(S.w, a + pfeil[0] * weit)), Math.max(0, Math.min(S.h, b + pfeil[1] * weit))];
      S.ziel = { finger: p, q: ziel(zuBild(p)) };
    } else if (pfeil) { S.ruck = null; S.x -= pfeil[0] * 60; S.y -= pfeil[1] * 60; }
    else if ((e.key === "Enter" || e.key === " ") && malt && S.ziel) setze(S.ziel.q);
    else if (e.key === "+" || e.key === "-") { zoome(e.key === "+" ? 1.5 : 1 / 1.5, S.w / 2, S.h / 2); massstab(); }
    else return;
    if (S?.werkzeug === "zeiger") S.ziel = null;
    e.preventDefault(); zeichne();
  };
  cv.onblur = () => { if (S && !S.finger.size) { S.ziel = null; zeichne(); } };
  cv.onwheel = e => { e.preventDefault(); zoome(Math.exp(-e.deltaY / 400), ...lage(e)); massstab(); zeichne(); };
}
if (!amGeraet) document.addEventListener("keydown", e => { if (e.key === "Escape" && S && !document.querySelector("dialog[open]") && $("#karte").hidden) zurueckImPlan(); });
