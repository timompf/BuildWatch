// Update der App: suchen, ankündigen, nach Bestätigung installieren. Laden und Übergabe an Android: app/android/src/Update.java
import NEU from "./neu.js";
import { jetztSichern } from "./plan.js";
import { $, h, knopf, fenster, meldung, update } from "./teile.js";

const TAG = 864e5, hier = NEU[0].version;
let vonHand = false; // dann gibt es immer eine Antwort
let bekannt = ""; // Version aus der letzten Suche, seit die App läuft. Erst dann weiß auch Update.java, was zu laden ist
let offen = null; // das gezeigte Fenster

export function neuer(a, b) {
  const z = v => /^\d+\.\d+\.\d+$/.test(v) ? v.split(".").map(Number) : null, x = z(a), y = z(b);
  if (!x || !y) return false;
  const i = x.findIndex((n, k) => n !== y[k]);
  return i >= 0 && x[i] > y[i];
}
const da = () => { const [version, bytes] = (localStorage.updateDa ?? "").split(" "); return neuer(version, hier) ? { version, bytes: +bytes } : null; };

export function updateSuchen(hand = false) {
  if (!update) return;
  if (hand) { vonHand = true; meldung("Nach Updates wird gesucht …"); }
  else if (localStorage.updateAus || Math.abs(Date.now() - (localStorage.updateGesucht ?? 0)) < TAG) return;
  update.suchen();
}

/** Eintrag auf der Startseite. */
export function updateHinweis() {
  const u = update && da();
  return u && h("div", { className: "projekt neues update" },
    h("button", { type: "button", onclick: zeigen }, h("strong", {}, `Version ${u.version} ist da`), h("span", { className: "leise" }, "Antippen, um das Update zu installieren")),
    knopf("zu", "Update später", e => { localStorage.removeItem("updateDa"); e.currentTarget.closest(".update").remove(); }));
}

/** Für „Über die App“. */
export const updateWahl = zu => update && h("div", { className: "updatewahl" },
  h("button", { type: "button", className: "neben", onclick: () => { zu(); updateSuchen(true); } }, "Nach Updates suchen"),
  h("label", { className: "haken" }, h("input", { type: "checkbox", checked: !localStorage.updateAus, onchange: e => { if (e.target.checked) localStorage.removeItem("updateAus"); else localStorage.updateAus = "ja"; } }),
    "Einmal am Tag beim Start nach Updates suchen"));

function zeigen() {
  const u = da();
  if (!u || offen) return;
  const balken = h("progress", { max: 100, value: 0, ariaLabel: "Fortschritt" }), stand = h("p", { role: "status" });
  const los = h("button", { type: "button", className: "haupt", onclick: async () => {
    los.disabled = true; stand.textContent = "Wird geladen …";
    await jetztSichern();
    bekannt ? update.installieren() : update.suchen();
  } }, "Jetzt installieren");
  const wieder = text => { stand.textContent = text; los.disabled = false; los.textContent = "Noch einmal versuchen"; };
  offen = { balken, wieder };
  fenster(f => [h("h2", {}, `Version ${u.version} ist da`),
    h("p", { className: "leise" }, `Installiert ist ${hier}. Download ${(u.bytes / 1e6).toLocaleString("de-DE", { maximumFractionDigits: 1 })} MB. Deine Projekte bleiben erhalten. Beim ersten Mal fragt Android, ob die App Updates installieren darf.`),
    balken, stand, h("div", { className: "unten" }, h("button", { type: "button", className: "neben", onclick: () => f() }, "Später"), los)], "updatefenster").then(() => { offen = null; });
}

/** Meldungen aus Update.java. */
export function updateAntwort(was, text) {
  if (was === "updateStand") { if (offen) offen.balken.value = +text; return; }
  if (was === "updateFrage") { offen?.wieder("Android fragt jetzt nach. Zum Installieren schließt sich die App, danach bitte neu öffnen."); return; }
  const hand = vonHand;
  vonHand = false;
  if (was === "updateFehler") {
    if (offen) { offen.balken.value = 0; offen.wieder(text); } else if (hand) meldung(text);
    return;
  }
  localStorage.updateGesucht = Date.now();
  bekannt = text.split(" ")[0];
  if (text) localStorage.updateDa = text; else localStorage.removeItem("updateDa");
  if (offen) return text ? update.installieren() : offen.wieder("Dieses Update gibt es nicht mehr.");
  document.querySelector("#start .update")?.remove();
  const e = updateHinweis();
  if (e) $("#start .liste")?.prepend(e);
  if (hand) text ? zeigen() : meldung(`Version ${hier} ist aktuell.`);
}
