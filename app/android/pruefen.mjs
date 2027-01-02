// Bedient die App im Emulator über die Entwicklerschnittstelle des WebView
import { execFileSync, spawnSync } from "node:child_process";
import { copyFileSync, readFileSync, statSync, writeFileSync } from "node:fs";
import { createServer } from "node:http";

const APP = "io.github.timompf.buildwatch.vorort", adb = (...a) => execFileSync("adb", a, { maxBuffer: 1 << 28, timeout: 60000 }), sh = c => adb("shell", c).toString().trim();
const warte = ms => new Promise(j => setTimeout(j, ms)), sag = t => console.log(`::notice::${t}`);
const bild = n => writeFileSync(`pruefung/${n}.png`, adb("exec-out", "screencap", "-p"));
async function bis(was, fn, ms = 60000) {
  let letzte;
  for (const ende = Date.now() + ms; Date.now() < ende; await warte(500)) { try { letzte = await fn(); if (letzte) return letzte; } catch (e) { letzte = e.message; } }
  bild("fehler");
  if (ws) console.log("Seite: " + await js("document.body.innerText.slice(0, 600) + '\\nEreignisse: ' + (globalThis.spur ?? []).slice(-25).join(' ') + '\\nFokus: ' + document.activeElement?.tagName + document.hasFocus()").catch(e => e.message));
  console.log(sh("logcat -d -t 3000 | grep -E 'UriGrants|AndroidRuntime|chromium|vorort' | tail -25"));
  console.log(`::error::Nicht erreicht: ${was}. Zuletzt: ${String(letzte).slice(0, 300)}. Vorn: ${vorn()}`);
  process.exit(1);
}
const vorn = () => /topResumedActivity=.*? (\S+\/\S+)/.exec(sh("dumpsys activity activities"))?.[1] ?? "";

let ws, nr = 0;
async function verbinden() {
  const pid = await bis("App läuft", () => sh(`pidof ${APP} || true`));
  adb("forward", "tcp:9333", `localabstract:webview_devtools_remote_${pid}`);
  const seite = await bis("Seite geladen", async () => (await (await fetch("http://127.0.0.1:9333/json")).json()).find(p => p.type === "page" && p.url.endsWith("index.html")));
  ws = new WebSocket(seite.webSocketDebuggerUrl);
  await new Promise((j, n) => { ws.onopen = j; ws.onerror = n; });
}
const js = (expression, ms = 20000) => new Promise((j, n) => {
  const id = ++nr, uhr = setTimeout(() => n(new Error("keine Antwort")), ms);
  ws.addEventListener("message", function l(e) {
    const m = JSON.parse(e.data);
    if (m.id !== id) return;
    clearTimeout(uhr); ws.removeEventListener("message", l);
    m.result?.exceptionDetails ? n(new Error(m.result.exceptionDetails.exception?.description)) : j(m.result?.result?.value);
  });
  ws.send(JSON.stringify({ id, method: "Runtime.evaluate", params: { expression, awaitPromise: true, returnByValue: true, userGesture: true } }));
});
/** Element antippen wie ein Finger, an seiner Stelle auf dem Bildschirm. */
async function tippe(q, dx = .5, dy = .5) {
  const lage = () => js(`(() => { const b = document.querySelector(${JSON.stringify(q)}).getBoundingClientRect(); return [(b.x + b.width * ${dx}) * devicePixelRatio, (b.y + b.height * ${dy}) * devicePixelRatio]; })()`);
  await bis(`Element ${q}`, () => js(`!!document.querySelector(${JSON.stringify(q)})`), 20000);
  let [x, y] = await lage();
  for (let n = 0; n < 20; n++) { // Tastatur und Fenster können sich noch bewegen
    await warte(250);
    const [a, b] = await lage();
    if (a === x && b === y) break;
    [x, y] = [a, b];
  }
  // Nach einem Wechsel der Ansicht verschluckt der Emulator manchmal einen Tipp. Wiederholt wird nur, was die Seite nicht erreicht hat
  const vorher = await js("globalThis.tipps");
  for (let n = 0; n < 3; n++) {
    sh(`input tap ${Math.round(x)} ${Math.round(y + oben)}`);
    await warte(600);
    for (let k = 0; k < 10 && await js("globalThis.tipps") === vorher; k++) await warte(300);
    if (await js("globalThis.tipps") !== vorher) return;
    console.log(`Tipp auf ${q} kam nicht an`);
  }
}
let oben = 0;

// Projekt mit Kamera, geschrieben mit dem Programm
execFileSync("python", ["-c", `
from buildwatch import store
from buildwatch.model import Device, Project, Sheet
png = open("icons/buildwatch/linux/hicolor/512x512/apps/buildwatch.png", "rb").read()
store.save(Project(name="Probe", sheets=[Sheet(name="Hof", image=png, width=512, height=512, m_per_px=.05, devices=[Device(name="K01", x=60, y=60)])]), "pruefung/probe.zip")
`]);
sh(`am start -W -n ${APP}/.Haupt`);
await verbinden();
await bis("Übersicht", () => js(`document.body.innerText.includes("Noch kein Projekt")`));
// Abstand der Seite zum oberen Rand messen: einmal tippen und nachsehen, wo es ankommt. Die Angaben von dumpsys stimmen kurz nach dem Start nicht
await js(`addEventListener("pointerdown", e => { globalThis.tipp = e.clientY; globalThis.tipps = (globalThis.tipps ?? 0) + 1; }, true)`);
await warte(2000);
// Kurz nach dem Start verschluckt der Emulator manchmal einen Tipp, deshalb wiederholen, bis einer ankommt
oben = 1200 - await bis("Probetipp", async () => { sh("input tap 540 1200"); await warte(1000); return js("globalThis.tipp"); }) * await js("devicePixelRatio");
bild("1-start");
const [w, h, d] = await js("[innerWidth, innerHeight, devicePixelRatio]");
sag(`App startet, ${w} × ${h} Punkte bei ${d}-facher Auflösung, Statusleiste ${Math.round(oben)} px, ${await js("navigator.userAgent.match(/Chrome\\/\\d+/)[0]")}`);

// Karten: erlaubter Dienst ja, fremder nein
const netz = u => js(`fetch("netz?u=" + encodeURIComponent(${JSON.stringify(u)})).then(async r => [r.status, (await r.blob()).size])`);
const k1 = await bis("Netz im Emulator", async () => { const k = await netz("https://tile.openstreetmap.org/17/68742/42503.png"); if (k[0] !== 200) throw new Error(`Status ${k[0]}`); return k; }, 90000);
const k2 = await netz("https://example.com/");
if (k2[0] !== 403) { console.log(`::error::Fremder Dienst nicht gesperrt: ${k2}`); process.exit(1); }
sag(`Kartenkachel: Status ${k1[0]}, ${k1[1]} Bytes. Fremder Dienst gesperrt`);

await js(`globalThis.spur = []; for (const t of ["pointerdown", "pointerup", "pointercancel", "mousedown", "click", "focusin", "focusout", "blur", "resize"]) addEventListener(t, e => spur.push(t + ":" + (e.target.tagName ?? "Fenster")), true)`);
// Luftbild je Bundesland: So wie das Gerät es holt, mit dessen Zertifikaten. Fremde Ausfälle nur melden
const orte = { BW: [48.778, 9.18], BY: [48.139, 11.566], BE: [52.517, 13.389], BB: [52.397, 13.058], HB: [53.079, 8.801], HH: [53.55, 9.993], HE: [50.082, 8.243], MV: [53.628, 11.414],
  NI: [52.373, 9.738], NW: [51.226, 6.776], RP: [49.999, 8.273], SL: [49.234, 6.996], SN: [51.051, 13.737], ST: [52.125, 11.632], SH: [54.323, 10.139], TH: [50.978, 11.029] };
const luft = await Promise.all(Object.entries(orte).map(([land, [lat, lon]]) => js(`(async () => {
  const D = (await import("./daten.js")).default, g = await import("./geo.js"), q = D.karten.find(q => q.laender.includes(g.land(${lat}, ${lon}))), z = 18, s = g.WELT / 2 ** z, [x, y] = g.hin(${lat}, ${lon});
  if (!q.laender.includes("DE-${land}")) return "${land} falsches Land";
  try { const r = await fetch("netz?u=" + encodeURIComponent(g.kachelUrl(q, Math.floor((x + g.WELT / 2) / s), Math.floor((g.WELT / 2 - y) / s), z)));
    if (!r.ok) return "${land} " + r.status + " " + (r.headers.get("X-Grund") ?? "");
    const b = await createImageBitmap(await r.blob()); return b.width === 512 ? "" : "${land} Breite " + b.width; } catch (e) { return "${land} " + e.message; }
})()`, 45000).catch(e => `${land} ${e.message}`)));
const ohne = luft.filter(Boolean);
if (ohne.length > 8 || ohne.some(t => t.includes("falsches"))) { console.log(`::error::Luftbilder fehlen: ${ohne.join(", ")}`); process.exit(1); }
console.log(ohne.length ? `::warning::Luftbild nicht abrufbar: ${ohne.join(", ")}` : "::notice::Luftbild aller 16 Bundesländer abrufbar");

// Standort: Erlaubnis wie ein Mensch geben, Lage kommt vom Emulator (Hannover, Neues Rathaus)
sh("cmd location set-location-enabled true");
adb("emu", "geo", "fix", "9.7372", "52.3673");
await tippe("footer .haupt");
await js(`document.querySelector("dialog input").value = "Standortprobe"`);
await tippe("dialog .haupt");
await bis("Neues Projekt", () => js(`!!document.querySelector(".anfang .wahl")`));
await js(`[...document.querySelectorAll(".anfang .wahl")].find(b => b.textContent.startsWith("Karte")).click()`);
const tastatur = () => /mInputShown=true/.test(sh("dumpsys input_method"));
await warte(1500);
await bis("Tastatur zu", async () => !tastatur() && await js("innerHeight") >= h);
await tippe(".orten");
console.log("Nach dem Antippen: " + await js(`document.querySelector("#karte footer p").textContent + " · Ortung an: " + Geraet.ortungAn() + " · " + spur.slice(-12).join(" ")`));
await bis("Frage nach dem Standort", () => /permissioncontroller/.test(vorn()), 20000);
bild("2-standort-frage");
sh("uiautomator dump /sdcard/u.xml");
const [, x1, y1, x2, y2] = /permission_allow_foreground_only_button"[^>]*bounds="\[(\d+),(\d+)\]\[(\d+),(\d+)\]"/.exec(sh("cat /sdcard/u.xml"));
sh(`input tap ${(+x1 + +x2) / 2} ${(+y1 + +y2) / 2}`);
await bis("Standort gefunden", () => { adb("emu", "geo", "fix", "9.7372", "52.3673"); return js(`/^Ausschnitt/.test(document.querySelector("#karte footer p").textContent)`); });
await js(`[...document.querySelectorAll("#karte footer button")].find(b => b.textContent === "Luftbild").click()`);
await bis("Luftbild am Standort", () => js(`/Niedersachsen|LGLN/.test(document.querySelector(".quelle").textContent)`), 10000);
await warte(8000);
bild("2-standort-luftbild");
sag(`Standort und Luftbild ohne Adresssuche: ${await js(`document.querySelector("#karte footer p").textContent + " · " + document.querySelector(".quelle").textContent`)}`);
await js("zurueck(); zurueck()");

// Datei aus einer anderen App öffnen
adb("push", "pruefung/probe.zip", "/sdcard/Download/probe.zip");
sh("content call --uri content://media --method scan_volume --arg external_primary");
const id = await bis("Datei im Medienspeicher", () => /_id=(\d+)/.exec(sh(`content query --uri content://media/external/file --projection _id --where "_display_name='probe.zip'"`))?.[1]);
// Als Nutzer „shell“: Freigaben von root lehnt Android ab
sh(`su shell am start -W -a android.intent.action.VIEW -d content://media/external/file/${id} -t application/zip --grant-read-uri-permission -n ${APP}/.Haupt`);
await bis("Projekt geöffnet", () => js(`document.querySelector(".titel strong")?.textContent === "Probe"`));
sag("Projektdatei aus einer anderen App geöffnet");

// Notiz und Zone mit dem Finger
await tippe(".werkzeug button:nth-child(2)");
await tippe(".flaeche canvas", .5, .4);
await bis("Notizfeld", () => js(`document.activeElement?.tagName === "TEXTAREA"`));
await warte(1500);
bild("2-tastatur");
sh("input text 'Vor%sOrt'");
const frei = await js(`[innerHeight, document.querySelector(".angaben").getBoundingClientRect().bottom]`);
sag(`Mit Tastatur: ${frei[0]} Punkte Höhe, Angaben enden bei ${Math.round(frei[1])}`);
sh("input keyevent KEYCODE_BACK"); // schließt die Tastatur
await warte(1000);
await tippe(".fotos .neu");
const kamera = await bis("Kamera geöffnet", () => { const v = vorn(); return !v.startsWith(APP) && v; }, 20000);
sag(`Kamera öffnet: ${kamera}`);
// Erst wieder „Zurück“, wenn die Kamera sicher noch offen ist: Ein zweites trifft sonst die App und schließt das Projekt
for (let i = 0; i < 6 && !vorn().startsWith(APP); i++) { sh("input keyevent KEYCODE_BACK"); for (let n = 0; n < 40 && !vorn().startsWith(APP); n++) await warte(500); }
await bis("Zurück aus der Kamera", () => vorn().startsWith(APP));
await tippe(".werkzeug button:nth-child(3)");
for (const [x, y] of [[.3, .4], [.7, .4], [.7, .6]]) await tippe(".flaeche canvas", x, y);
await tippe(".zeichnen .haupt");
await bis("Zone gezeichnet", () => js(`document.querySelector(".angaben h2")?.textContent === "Überwachungszone"`));
bild("3-zone");
sag("Notiz und Zone mit dem Finger gezeichnet");
await tippe(".werkzeug button:nth-child(5)");
await tippe(".arten button:nth-child(2)");
await tippe(".flaeche canvas", .25, .7);
await bis("Baum gesetzt", () => js(`document.querySelector(".angaben h2")?.textContent === "Baum"`));
await tippe('[aria-label="Durchmesser der Krone in m: mehr"]');
await bis("Krone geändert", () => js(`document.querySelector('[aria-label="Durchmesser der Krone in m"]').value === "5,50"`));
await tippe(".werkzeug button:nth-child(6)");
await tippe(".flaeche canvas", .7, .75);
await bis("Leuchte gesetzt", () => js(`document.querySelector(".angaben h2")?.textContent === "L01"`));
bild("3-baum-leuchte");
sag("Baum und Leuchte gesetzt, Krone geändert");

// Große Schrift aus den Android-Einstellungen: nichts darf seitlich herausragen
sh("settings put system font_scale 2.0");
await bis("Große Schrift", () => js(`parseFloat(getComputedStyle(document.querySelector(".titel strong")).fontSize) >= 30 || document.querySelector(".werkzeug").offsetHeight > 90`), 20000);
await warte(1000);
bild("3-grosse-schrift");
const raus = await js(`[...document.querySelectorAll("#plan button")].filter(b => b.checkVisibility() && (b.getBoundingClientRect().right > innerWidth + 1 || b.scrollWidth > b.clientWidth + 2)).map(b => b.ariaLabel || b.textContent).join(", ")`);
if (raus) { console.log(`::error::Bei doppelter Schrift zu breit: ${raus}`); process.exit(1); }
sag("Doppelte Schriftgröße passt");
sh("settings put system font_scale 1.0");
await bis("Normale Schrift", () => js(`document.querySelector(".werkzeug").offsetHeight < 90`), 20000);
await warte(1000);

// Weitergeben
await tippe('[aria-label="Weitergeben"]');
sag(`Teilen öffnet: ${await bis("Teilen-Auswahl", () => { const v = vorn(); return !v.startsWith(APP) && v; }, 20000)}`);
bild("4-teilen");
adb("pull", `/data/data/${APP}/cache/ablage/Probe.buildwatch`, "pruefung/Probe.buildwatch");
sh("input keyevent KEYCODE_BACK");
await bis("Zurück aus dem Teilen", () => vorn().startsWith(APP));

// Neustart: alles noch da
sh(`am force-stop ${APP}`); sh(`am start -W -n ${APP}/.Haupt`);
await verbinden();
await bis("Projekt nach Neustart", () => js(`document.querySelector(".projekt")?.innerText.includes("1 Notiz")`));
bild("5-neustart");
sag("Nach dem Neustart ist alles noch da");

// Update: gleiche App, aber mit diesem Server statt GitHub
const U = process.env.UPDATE, PAKET = "BuildWatch-Vor-Ort-99.0.0.apk";
createServer((a, b) => {
  const liste = () => JSON.stringify({ tag_name: "v99.0.0", assets: [{ name: PAKET, size: statSync(`${U}/v99.0.0/${PAKET}`).size }] });
  try { b.end(a.url === "/liste" ? liste() : readFileSync(U + (a.url === `/v99.0.0/${PAKET}` ? a.url : "/fehlt"))); } catch { b.statusCode = 404; b.end(); }
}).listen(8770, "0.0.0.0");
const version = () => /versionName=(\S+)/.exec(sh(`dumpsys package ${APP}`))[1];
/** Knopf in einem Fenster des Systems antippen. */
const systemknopf = name => bis(`Systemknopf ${name}`, () => {
  sh("uiautomator dump /sdcard/f.xml");
  const k = new RegExp(`<node [^>]*text="${name}"[^>]*bounds="\\[(\\d+),(\\d+)\\]\\[(\\d+),(\\d+)\\]"`, "i").exec(sh("cat /sdcard/f.xml"));
  if (!k) return false;
  sh(`input tap ${(+k[1] + +k[3]) / 2} ${(+k[2] + +k[4]) / 2}`);
  return true;
});
const status = () => js(`document.querySelector(".updatefenster [role=status]")?.textContent`), alt = version();
adb("install", "-r", `${U}/probe.apk`);
sh(`appops set ${APP} REQUEST_INSTALL_PACKAGES allow`); // die Erlaubnis gibt sonst der Nutzer in den Einstellungen
copyFileSync(`${U}/fremd.apk`, `${U}/v99.0.0/${PAKET}`);
sh(`am start -W -n ${APP}/.Haupt`);
await verbinden();
// Die echte App hat am Anfang schon bei GitHub gesucht, wenn das Netz da war. Dann wäre erst morgen die nächste Suche fällig
await js("localStorage.removeItem('updateGesucht'); globalThis.alt = true; setTimeout(() => location.reload(), 100); 0");
await bis("Seite neu geladen", () => js("!globalThis.alt && document.readyState === 'complete'"));
await js(`addEventListener("pointerdown", () => { globalThis.tipps = (globalThis.tipps ?? 0) + 1; }, true)`);
await bis("Update beim Start angeboten", () => js(`document.querySelector("#start .update strong")?.textContent === "Version 99.0.0 ist da"`));
bild("6-update");
await tippe("#start .update button");
await tippe(".updatefenster .haupt");
const nein = await bis("Fremd signiertes Update abgelehnt", async () => { // manche Fassungen fragen erst und lehnen dann ab
  const s = await status();
  if (/Herausgeber|abgelehnt/.test(s)) return s;
  if (!vorn().startsWith(APP)) { sh("uiautomator dump /sdcard/f.xml"); const k = /<node [^>]*text="(?:Update|OK|Done)"[^>]*bounds="\[(\d+),(\d+)\]\[(\d+),(\d+)\]"/i.exec(sh("cat /sdcard/f.xml")); if (k) sh(`input tap ${(+k[1] + +k[3]) / 2} ${(+k[2] + +k[4]) / 2}`); }
  return false;
});
if (version() !== alt) { console.log("::error::Fremd signiertes Update installiert"); process.exit(1); }
sag(`Fremd signiertes Update: ${nein}`);
copyFileSync(`${U}/neu.apk`, `${U}/v99.0.0/${PAKET}`);
sh("am force-stop " + APP); sh(`am start -W -n ${APP}/.Haupt`); // Größe des Pakets neu erfragen: beim Antippen, nicht beim Start
await verbinden();
await js(`addEventListener("pointerdown", () => { globalThis.tipps = (globalThis.tipps ?? 0) + 1; }, true)`);
await tippe("#start .update button");
await tippe(".updatefenster .haupt");
await bis("Android fragt nach", () => !vorn().startsWith(APP));
bild("7-nachfrage");
if (version() !== alt) { console.log("::error::Ohne Nachfrage installiert"); process.exit(1); }
await systemknopf("Update");
await bis("Update installiert", () => version() === "99.0.0");
await warte(2000);
sh(`am start -W -n ${APP}/.Haupt`);
await verbinden();
await bis("Projekt nach dem Update", () => js(`document.querySelector(".projekt:not(.neues)")?.innerText.includes("1 Notiz")`));
bild("8-nach-update");
sag(`Update von ${alt} auf 99.0.0 nach Bestätigung installiert, Projekt ist noch da`);
if (/FATAL EXCEPTION/.test(spawnSync("adb", ["logcat", "-d"], { maxBuffer: 1 << 28 }).stdout.toString().split("\n").filter(l => /AndroidRuntime/.test(l)).join("\n"))) { console.log("::error::Absturz im Protokoll"); process.exit(1); }
process.exit(0);
