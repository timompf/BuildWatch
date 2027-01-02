// Übersicht der Projekte und Projektdateien
import D from "./daten.js";
import NEU from "./neu.js";
import { neueId, neuesProjekt, pruefe, bilder, notizen } from "./model.js";
import * as zip from "./zip.js";
import * as speicher from "./speicher.js";
import { oeffnen, zurueckImPlan, jetztSichern, offenerSatz } from "./plan.js";
import { updateSuchen, updateHinweis, updateAntwort, updateWahl } from "./update.js";
import { $, h, icon, knopf, feld, fenster, frage, menue, meldung, waehlen, weitergeben, eingang } from "./teile.js";

const zeit = t => { const d = new Date(t), heute = d.toDateString() === new Date().toDateString(); return heute ? `heute ${d.toLocaleTimeString("de-DE", { hour: "2-digit", minute: "2-digit" })}` : d.toLocaleDateString("de-DE"); };

async function start() {
  const alle = (await speicher.liste()).sort((a, b) => b.geaendert - a.geaendert);
  const zeile = s => {
    const p = s.projekt, n = notizen(p).length, neu = s.geaendert > (s.weitergegeben ?? 0);
    return h("div", { className: "projekt" },
      h("button", { type: "button", onclick: () => zeige(s.id) }, h("strong", {}, p.name), h("span", { className: "leise" }, [p.customer, p.address].filter(Boolean).join(" · ") || "Ohne Anschrift"),
        h("span", { className: "leise" }, `${n === 1 ? "1 Notiz" : n ? `${n} Notizen` : "Keine Notizen"} · geändert ${zeit(s.geaendert)}`),
        neu && h("span", { className: "offen" }, icon("teilen"), "Noch nicht weitergegeben")),
      knopf("mehr", `Mehr zu ${p.name}`, () => menue(p.name, [
        ["teilen", "Weitergeben", "Projektdatei per Mail, Cloud oder USB an den Rechner", () => ausgeben(s.id, "teilen")],
        ["sichern", "Als Datei sichern", "In einen Ordner auf diesem Gerät", () => ausgeben(s.id, "sichern")],
        ["tonne", "Vom Gerät löschen", neu ? "Die letzten Änderungen gibt es nur hier" : "Zuletzt weitergegeben " + zeit(s.weitergegeben), () => loesche(s)],
      ])));
  };
  $("#start").replaceChildren(
    h("header", {}, h("h1", {}, "BuildWatch Vor Ort"), knopf("info", "Über die App", ueber)),
    h("div", { className: "liste" }, hinweis(alle.length), updateHinweis(), alle.length ? alle.map(zeile) : h("div", { className: "leer" }, h("h2", {}, "Noch kein Projekt"),
      h("p", { className: "leise" }, "Öffne eine Projektdatei aus BuildWatch oder lege beim Kunden ein neues Projekt an."))),
    h("footer", {}, h("button", { type: "button", className: "neben", onclick: laden }, "Datei öffnen"), h("button", { type: "button", className: "haupt", onclick: neu }, "Neues Projekt")));
  $("#plan").hidden = true; $("#start").hidden = false;
}

/** Nach einem Update einmal zeigen, was neu ist. Wer die App frisch installiert, braucht das nicht. */
function hinweis(benutzt) {
  const v = NEU[0].version, gesehen = () => { localStorage.gesehen = v; };
  if (localStorage.gesehen === v) return null;
  if (!localStorage.gesehen && !benutzt) return gesehen();
  const e = h("div", { className: "projekt neues" }, h("button", { type: "button", onclick: () => { gesehen(); e.remove(); ueber(); } }, h("strong", {}, `Neu in Version ${v}`), h("span", { className: "leise" }, "Antippen, um die Neuerungen zu lesen")),
    knopf("zu", "Hinweis schließen", () => { gesehen(); e.remove(); }));
  return e;
}
function ueber() {
  const punkte = n => h("ul", {}, n.punkte.map(t => h("li", {}, t))), [n, ...alt] = NEU;
  fenster(f => [h("h2", {}, "BuildWatch Vor Ort"), h("p", { className: "leise" }, `Version ${n.version} vom ${n.datum}`), h("h3", {}, "Neu in dieser Version"), punkte(n),
    updateWahl(f),
    h("details", {}, h("summary", {}, "Frühere Versionen"), alt.flatMap(a => [h("h3", {}, `${a.version} vom ${a.datum}`), punkte(a)])),
    h("div", { className: "unten" }, h("button", { type: "button", className: "haupt", autofocus: true, onclick: () => f() }, "Schließen"))]);
}

async function zeige(id) {
  const { satz, dateien } = await speicher.laden(id);
  $("#start").hidden = true;
  oeffnen(satz, dateien, { zu: start, ausgeben });
}

async function loesche(s) {
  if (await frage(`„${s.projekt.name}“ löschen?`, "Das Projekt samt Fotos wird von diesem Gerät entfernt. Das lässt sich nicht rückgängig machen.", "Löschen", true)) { await speicher.loeschen(s.id); start(); }
}

function neu() {
  const n = h("input", { required: true, maxLength: 120 }), k = h("input", { maxLength: 200 }), a = h("input", { maxLength: 300, placeholder: "Straße Hausnummer, Ort" });
  fenster(f => h("form", { onsubmit: e => { e.preventDefault(); f([n, k, a].map(i => i.value.trim())); } }, h("h2", {}, "Neues Projekt"), feld("Name", n), feld("Kunde (optional)", k), feld("Anschrift (optional)", a),
    h("div", { className: "unten" }, h("button", { type: "button", className: "neben", onclick: () => f() }, "Abbrechen"), h("button", { className: "haupt" }, "Anlegen"))))
    .then(async w => { if (!w) return; const s = { id: neueId(), projekt: neuesProjekt(...w), geaendert: Date.now() }; await speicher.sichern(s); zeige(s.id); });
}

async function laden() {
  const [d] = await waehlen("*/*");
  if (d) lies(new Uint8Array(await d.arrayBuffer()));
}

export async function lies(b) {
  try {
    const dateien = await zip.lesen(b), roh = dateien.get("projekt.json");
    if (!roh) throw new Error("Das ist keine BuildWatch-Projektdatei.");
    let j;
    try { j = JSON.parse(new TextDecoder().decode(roh)); } catch { throw new Error("Die Datei ist beschädigt oder keine BuildWatch-Projektdatei."); }
    if (j.format > D.format) throw new Error("Die Datei stammt aus einer neueren Version von BuildWatch. Aktualisiere die App.");
    const projekt = pruefe(j.projekt);
    dateien.delete("projekt.json");
    const plaene = new Set(projekt.sheets.map(s => s.id)), alt = (await speicher.liste()).find(s => s.projekt.sheets.some(x => plaene.has(x.id)));
    let id = neueId();
    if (alt) {
      const w = await fenster(f => [h("h2", {}, "Projekt ist schon auf dem Gerät"),
        h("p", { className: "leise" }, `„${alt.projekt.name}“, geändert ${zeit(alt.geaendert)}${alt.geaendert > (alt.weitergegeben ?? 0) ? " und noch nicht weitergegeben" : ""}.`),
        h("div", { className: "unten" }, h("button", { className: "neben", onclick: () => f("ersetzen") }, "Ersetzen"), h("button", { className: "haupt", onclick: () => f("beide") }, "Beide behalten"))]);
      if (!w) return;
      if (w === "ersetzen") id = alt.id;
    }
    const jetzt = Date.now();
    await jetztSichern();
    await speicher.sichern({ id, projekt, geaendert: jetzt, weitergegeben: jetzt }, dateien, true);
    zeige(id);
  } catch (e) { meldung(e.message || "Die Datei lässt sich nicht öffnen."); }
}

async function ausgeben(id, art) {
  try {
    const { satz, dateien } = await speicher.laden(id), p = satz.projekt, da = bilder(p);
    const json = new TextEncoder().encode(JSON.stringify({ format: D.format, projekt: p }));
    const teile = [["projekt.json", json], ...[...dateien].filter(([n]) => da.has(n))];
    const name = (p.name.replace(/[\\/:*?"<>|\x00-\x1f]+/g, " ").trim().slice(0, 80) || "Projekt") + ".buildwatch";
    await weitergeben(await zip.schreiben(teile), name, art);
    if (art === "teilen") await vermerkt(id);
    else offen = id;
  } catch (e) { meldung(e.message || "Die Datei lässt sich nicht schreiben."); }
}
let offen = null;
async function vermerkt(id) {
  const satz = offenerSatz(id) ?? (await speicher.laden(id)).satz;
  satz.weitergegeben = Date.now();
  await speicher.sichern(satz);
  if (!$("#start").hidden) start();
}

// --- Aufrufe vom Gerät ---
globalThis.vomGeraet = (was, text) => {
  if (was === "gesichert") { meldung("Datei gesichert"); if (offen) vermerkt(offen); offen = null; }
  if (was === "fehler") meldung(text);
  if (was.startsWith("update")) updateAntwort(was, text);
  if (was === "eingang") eingegangen();
};
/** Zurück-Taste. false: Die App darf sich schließen. */
globalThis.zurueck = () => {
  const d = [...document.querySelectorAll("dialog[open]")].at(-1);
  if (d) d.close();
  else if (!$("#karte").hidden) { if (!$("#karte").inert) $("#karte").zurueck(); }
  else if (!$("#plan").hidden) zurueckImPlan();
  else return false;
  return true;
};
async function eingegangen() {
  if (!eingang()) return;
  const r = await fetch("eingang");
  r.ok ? lies(new Uint8Array(await r.arrayBuffer())) : meldung("Die Datei lässt sich nicht lesen.");
}

navigator.storage?.persist?.();
document.fonts.load("600 14px Barlow"); document.fonts.load("500 12px Barlow");
try { new CompressionStream("deflate-raw"); } catch { fenster(f => [h("h2", {}, "System-WebView ist zu alt"), h("p", { className: "leise" }, "Aktualisiere „Android System WebView“ und Chrome im Play Store. Ohne das lassen sich keine Projektdateien schreiben."), h("div", { className: "unten" }, h("button", { className: "haupt", onclick: () => f() }, "Verstanden"))]); }
start().then(eingegangen).then(() => updateSuchen()).catch(() => meldung("Der Speicher auf diesem Gerät ist nicht verfügbar."));
