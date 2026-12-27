// Karte mit Adresssuche. Der sichtbare Ausschnitt wird mit exaktem Maßstab zum Plan.
import D from "./daten.js";
import * as geo from "./geo.js";
import { neuerPlan, neuesHindernis } from "./model.js";
import { massstab, meter } from "./render.js";
import { $, h, icon, knopf, netz, alsBild, frage, ortungAn } from "./teile.js";

const LUFT = 15, MAL = 2; // gröbste Stufe, die alle Landesdienste zeigen; so oft wird ein Kartenbild erneut geholt
let letzte = 0;
const warte = ms => new Promise(j => setTimeout(j, ms));

/** Zeigt die Karte. Ergebnis: { blatt, daten, anschrift } oder null */
export function karte(anschrift) {
  return new Promise(fertig => {
    const wurzel = $("#karte"), cv = h("canvas", { "aria-label": "Karte. Pfeiltasten verschieben, Plus und Minus zoomen", role: "application", tabIndex: 0 }), c = cv.getContext("2d");
    let quelle = D.karten[0], [cx, cy] = geo.hin(51.2, 10.4), k = 3000, w = 1, hh = 1, dpr = 1, ort = "", genau = null, bild = 0, weg = false, grund = "";
    const kacheln = new Map(), offen = new Map(), fehler = new Map(), finger = new Map();

    const suche = h("input", { type: "search", placeholder: "Adresse suchen", "aria-label": "Adresse", value: anschrift ?? "", enterKeyHint: "search" });
    const treffer = h("div", { className: "treffer", hidden: true }), info = h("p", { className: "leise", role: "status" }), herkunft = h("div", { className: "quelle" });
    const nehmen = h("button", { type: "button", className: "haupt", onclick: uebernehmen }, "Ausschnitt übernehmen");
    const alsKarte = h("button", { type: "button", onclick: () => setze(D.karten[0]) }, "Karte"), alsLuft = h("button", { type: "button", onclick: luftbild }, "Luftbild");
    const orten = knopf("standort", "Mein Standort", standort, { className: "icon orten" });
    const schweb = h("div", { className: "schweb" }, orten, knopf("plus", "Näher heran", () => zoomen(1 / 1.6, w / 2, hh / 2)), knopf("minus", "Weiter weg", () => zoomen(1.6, w / 2, hh / 2)));
    const flaeche = h("div", { className: "flaeche" }, cv, h("div", { className: "rand" }, schweb, herkunft), treffer);
    wurzel.replaceChildren(
      h("div", { className: "leiste" }, knopf("zurueck", "Zurück", () => schluss(null)), h("form", { onsubmit: e => { e.preventDefault(); suche.blur(); finden(); } }, suche), knopf("suche", "Suchen", () => { suche.blur(); finden(); })),
      flaeche, h("footer", {}, info, h("div", { className: "zwei" }, alsKarte, alsLuft), nehmen));
    $("#plan").hidden = true; wurzel.hidden = false;
    wurzel.zurueck = () => treffer.hidden ? schluss(null) : (treffer.hidden = true);

    const groesse = new ResizeObserver(() => {
      dpr = Math.min(devicePixelRatio || 1, 3); w = flaeche.clientWidth; hh = flaeche.clientHeight;
      cv.width = w * dpr; cv.height = hh * dpr; malen();
    });
    groesse.observe(flaeche);

    const sicht = () => { if (document.hidden) ruhe(); else if (ich || folgt) suchen(); };
    document.addEventListener("visibilitychange", sicht);

    function schluss(e) { weg = true; ruhe(); document.removeEventListener("visibilitychange", sicht); groesse.disconnect(); for (const a of offen.values()) a.abort(); for (const b of kacheln.values()) b.close(); wurzel.hidden = true; $("#plan").hidden = false; wurzel.replaceChildren(); fertig(e); }
    const mitte = () => geo.her(cx, cy), boden = () => geo.boden(mitte()[0], k);
    const stufe = () => Math.max(quelle.wms ? LUFT : 3, Math.min(quelle.zoom, Math.ceil(Math.log2(geo.WELT / geo.kachelPx(quelle) / (k / Math.min(dpr, 2))) - .35)));

    function* sichtbar(z) {
      const g = geo.WELT / 2 ** z, n = 2 ** z, x0 = cx - w / 2 * k + geo.WELT / 2, y0 = geo.WELT / 2 - cy - hh / 2 * k;
      for (let y = Math.max(0, Math.floor(y0 / g)); y <= Math.min(n - 1, Math.floor((y0 + hh * k) / g)); y++)
        for (let x = Math.max(0, Math.floor(x0 / g)); x <= Math.min(n - 1, Math.floor((x0 + w * k) / g)); x++) yield [z, x, y];
    }
    function malen() { if (!bild && !weg) bild = requestAnimationFrame(() => { bild = 0; if (!weg) { passend(); zeichne(); laden(); } }); }

    /** Kacheln in eine Fläche mit `f` Bildpunkten je Bildschirmpunkt zeichnen. */
    function kachelnAuf(x, f, z) {
      const g = geo.WELT / 2 ** z, l = cx - w / 2 * k + geo.WELT / 2, o = geo.WELT / 2 - cy - hh / 2 * k;
      for (const [, tx, ty] of sichtbar(z)) {
        const a = Math.round((tx * g - l) / k * f), b = Math.round((ty * g - o) / k * f), r = Math.round(((tx + 1) * g - l) / k * f), u = Math.round(((ty + 1) * g - o) / k * f);
        const im = kacheln.get(`${z}/${tx}/${ty}`);
        if (im) { x.drawImage(im, a, b, r - a, u - b); continue; }
        for (let n = 1; n < 7 && z - n > 2; n++) { // gröbere Kachel als Platzhalter
          const p = kacheln.get(`${z - n}/${tx >> n}/${ty >> n}`);
          if (p) { const s = p.width / 2 ** n; x.drawImage(p, tx % 2 ** n * s, ty % 2 ** n * s, s, s, a, b, r - a, u - b); break; }
        }
      }
    }
    function zeichne() {
      c.setTransform(1, 0, 0, 1, 0, 0);
      c.fillStyle = "#DDE4E8"; c.fillRect(0, 0, cv.width, cv.height);
      kachelnAuf(c, dpr, stufe());
      c.setTransform(dpr, 0, 0, dpr, 0, 0);
      if (ich) {
        const x = w / 2 + (ich.x - cx) / k, y = hh / 2 - (ich.y - cy) / k, r = ich.radius / k;
        const kreis = (r, farbe) => { c.fillStyle = farbe; c.beginPath(); c.arc(x, y, r, 0, 7); c.fill(); };
        if (r > 10) { kreis(r, "rgba(31,111,178,.16)"); c.strokeStyle = "rgba(31,111,178,.7)"; c.lineWidth = 1.5; c.stroke(); }
        kreis(10, "#fff"); kreis(7, "#1F6FB2");
      }
      const [l, t] = massstab(120, boden());
      c.fillStyle = "rgba(255,255,255,.9)"; c.beginPath(); c.roundRect(8, hh - 40, l + 20, 32, 5); c.fill();
      c.fillStyle = "#1A2A37"; c.fillRect(18, hh - 17, l, 3); c.font = "500 13px Barlow"; c.fillText(t, 18, hh - 22);
      herkunft.textContent = quelle.quelle;
      const nah = boden() <= 1;
      nehmen.disabled = !nah;
      const luecke = [...sichtbar(stufe())].some(t => fehler.get(t.join("/")) > MAL);
      if (!info.dataset.fest) info.textContent = luecke ? `${quelle.wms ? quelle.name : "Karte"} unvollständig. ${grund}` : !kacheln.size ? "Karte wird geladen …" : nah ? `Ausschnitt ${Math.round(w * boden())} × ${meter(hh * boden(), 0)}` : quelle.wms && k >= weit() ? "Weiter heraus geht es nur mit „Karte“" : "Näher heranzoomen, um den Ausschnitt zu übernehmen";
      orten.classList.toggle("an", folgt); orten.ariaPressed = String(folgt);
      alsKarte.classList.toggle("an", !quelle.wms); alsLuft.classList.toggle("an", quelle.wms);
      alsKarte.ariaPressed = String(!quelle.wms); alsLuft.ariaPressed = String(quelle.wms);
    }
    const sag = (t, fest = true) => { info.textContent = t; if (fest) { info.dataset.fest = 1; setTimeout(() => { delete info.dataset.fest; malen(); }, Math.max(5000, t.length * 90)); } };

    const wartet = new Set();
    let pause = 0;
    function laden() { clearTimeout(pause); pause = setTimeout(holen, 90); }
    function holen() { // nur sichtbare Kacheln, so verlangen es die Betreiber
      if (weg) return;
      const will = new Set([...sichtbar(stufe())].map(t => t.join("/")));
      for (const [n, a] of offen) if (!will.has(n)) { a.abort(); offen.delete(n); }
      for (const n of will) {
        if (offen.size >= 6) break;
        if (kacheln.has(n) || offen.has(n) || fehler.get(n) > MAL || wartet.has(n)) continue;
        const a = new AbortController(), [z, x, y] = n.split("/").map(Number), q = quelle;
        offen.set(n, a);
        netz(geo.kachelUrl(q, x, y, z), a.signal).then(r => r.blob()).then(b => createImageBitmap(b)).then(b => { if (q === quelle && !weg) kacheln.set(n, b); else b.close(); })
          .catch(e => { if (e.name !== "AbortError" && q === quelle) { fehler.set(n, (fehler.get(n) ?? 0) + 1); wartet.add(n); setTimeout(() => { wartet.delete(n); malen(); }, 1500); grund = e instanceof DOMException ? "Hier liefert der Dienst kein Bild." : e.message; } })
          .finally(() => { if (offen.get(n) === a) offen.delete(n); malen(); });
      }
      if (kacheln.size > 240) for (const [n, b] of kacheln) { if (kacheln.size <= 160) break; if (!will.has(n)) { b.close(); kacheln.delete(n); } }
    }
    const fehlt = () => [...sichtbar(stufe())].some(t => !kacheln.has(t.join("/")));

    function setze(q) {
      if (q === quelle) return;
      quelle = q;
      for (const a of offen.values()) a.abort();
      for (const b of kacheln.values()) b.close();
      offen.clear(); kacheln.clear(); fehler.clear(); grenze(); malen();
    }
    function luftbild() {
      const q = amtlich();
      if (!q) return sag("Luftbilder gibt es nur für Orte in Deutschland.");
      if (boden() > 60) return sag("Erst den Ort heranzoomen, die Adresse suchen oder „Mein Standort“ antippen."); // sonst landet man irgendwo
      fehler.clear(); setze(q); malen();
    }
    /** Luftbild des Landes in der Kartenmitte. Nahe der gesuchten Adresse gilt deren genaues Land. */
    function amtlich() {
      const land = genau && Math.hypot(genau.x - cx, genau.y - cy) < 1500 ? genau.land : geo.land(...mitte());
      return D.karten.find(q => q.laender.includes(land));
    }
    /** Beim Verschieben über eine Landesgrenze den Dienst wechseln. */
    function passend() { if (quelle.wms && !finger.size) { const q = amtlich(); if (q && q !== quelle) setze(q); } }
    const weit = () => quelle.wms ? geo.WELT / 512 / 2 ** LUFT * 1.6 : 20000;
    const grenze = () => { k = Math.max(geo.WELT / 256 / 2 ** (quelle.zoom + 2), Math.min(k, weit())); };

    // --- Suche ---
    async function finden() {
      const q = suche.value.trim();
      if (!q) return;
      sag("Suche läuft …", false);
      await warte(Math.max(0, letzte + 1100 - Date.now())); // Nominatim erlaubt eine Anfrage je Sekunde
      letzte = Date.now();
      let l;
      try { l = await (await netz(`${D.suche}?${new URLSearchParams({ q, format: "jsonv2", addressdetails: 1, limit: 8, "accept-language": "de" })}`)).json(); }
      catch (e) { return sag(e instanceof SyntaxError ? "Der Suchdienst hat keine lesbare Antwort geliefert." : e.message); }
      if (weg) return;
      l = (Array.isArray(l) ? l : []).filter(e => typeof e.display_name === "string" && isFinite(e.lat) && isFinite(e.lon));
      if (!l.length) return sag("Keine Adresse gefunden. Schreibweise prüfen oder den Ort ergänzen.");
      if (l.length === 1) return hin(l[0]);
      treffer.replaceChildren(...l.map(e => h("button", { type: "button", className: "eintrag", onclick: () => hin(e) }, h("span", {}, e.display_name))));
      treffer.hidden = false;
    }
    function hin(e) {
      treffer.hidden = true;
      folgt = false; ort = geo.kurz(e.display_name, e.address);
      [cx, cy] = geo.hin(+e.lat, +e.lon); k = geo.WELT / 256 / 2 ** 19;
      genau = e.address?.["ISO3166-2-lvl4"] ? { x: cx, y: cy, land: e.address["ISO3166-2-lvl4"] } : null;
      if (quelle.wms && !amtlich()) setze(D.karten[0]);
      malen();
    }

    // --- Standort: nur auf Tippen, nur solange die Karte offen und sichtbar ist ---
    let ich = null, folgt = false, uhr = 0;
    function ruhe() { if (uhr) navigator.geolocation.clearWatch(uhr); uhr = 0; }
    function standort() {
      if (folgt) { folgt = false; ich = null; ruhe(); delete info.dataset.fest; return malen(); }
      if (!navigator.geolocation) return sag("Dieses Gerät liefert keinen Standort.");
      if (!ortungAn()) return sag("Der Standort ist am Gerät ausgeschaltet. Schalte ihn in den Schnelleinstellungen ein.");
      treffer.hidden = true; folgt = true;
      if (ich) { [cx, cy] = [ich.x, ich.y]; return malen(); }
      sag("Standort wird gesucht …", false); info.dataset.fest = 1; orten.classList.add("an");
      suchen();
    }
    function suchen() {
      ruhe();
      uhr = navigator.geolocation.watchPosition(({ coords: o }) => {
        if (weg) return;
        const erst = !ich, [x, y] = geo.hin(o.latitude, o.longitude);
        ich = { x, y, radius: o.accuracy / Math.cos(geo.rad(o.latitude)) };
        if (erst) {
          delete info.dataset.fest;
          k = Math.max(geo.WELT / 256 / 2 ** 19, ich.radius * 2.4 / Math.min(w, hh)); grenze();
          genau = null; ort = "";
          if (o.accuracy > 100) sag(`Standort nur auf ${meter(o.accuracy, 0)} genau. Im Freien wird er besser.`);
        }
        if (folgt) [cx, cy] = [x, y];
        malen();
      }, e => {
        if (weg || (ich && e.code !== 1)) return; // kurze Aussetzer: die letzte Lage bleibt stehen
        folgt = false; ich = null; ruhe();
        sag(e.code === 1 ? "Der Standort ist nicht erlaubt. Erlaube ihn in den Android-Einstellungen unter Apps, BuildWatch Vor Ort, Berechtigungen." : "Kein Standort gefunden. Versuche es im Freien noch einmal.");
        malen();
      }, { enableHighAccuracy: true, timeout: 30000, maximumAge: 5000 });
    }

    // --- Finger ---
    let vor = null;
    const lage = e => { const r = cv.getBoundingClientRect(); return [e.clientX - r.left, e.clientY - r.top]; };
    const zoomen = (f, x, y) => { const a = k; k *= f; grenze(); cx += (x - w / 2) * (a - k); cy -= (y - hh / 2) * (a - k); fehler.clear(); malen(); };
    cv.onpointerdown = e => { treffer.hidden = true; cv.setPointerCapture(e.pointerId); finger.set(e.pointerId, lage(e)); vor = null; };
    cv.onpointermove = e => {
      if (!finger.has(e.pointerId)) return;
      finger.set(e.pointerId, lage(e));
      const p = [...finger.values()], m = [p.reduce((s, q) => s + q[0], 0) / p.length, p.reduce((s, q) => s + q[1], 0) / p.length], d = p.length > 1 ? Math.hypot(p[0][0] - p[1][0], p[0][1] - p[1][1]) : 0;
      if (vor && vor.n === p.length) {
        folgt = false; cx -= (m[0] - vor.m[0]) * k; cy += (m[1] - vor.m[1]) * k;
        if (d && vor.d) zoomen(vor.d / d, ...m);
      }
      vor = { m, d, n: p.length }; malen();
    };
    cv.onpointerup = cv.onpointercancel = e => { finger.delete(e.pointerId); vor = null; malen(); };
    cv.onwheel = e => { e.preventDefault(); zoomen(Math.exp(e.deltaY / 400), ...lage(e)); };

    cv.onkeydown = e => {
      const r = { ArrowLeft: [-1, 0], ArrowRight: [1, 0], ArrowUp: [0, 1], ArrowDown: [0, -1] }[e.key];
      if (r) { folgt = false; cx += r[0] * 60 * k; cy += r[1] * 60 * k; malen(); }
      else if (e.key === "+" || e.key === "-") zoomen(e.key === "+" ? 1 / 1.6 : 1.6, w / 2, hh / 2);
      else return;
      e.preventDefault();
    };

    // --- Übernehmen ---
    async function uebernehmen() {
      if (fehlt() && !await frage("Es fehlen noch Kartenbilder", "Warte kurz, bis die Karte vollständig ist, oder übernimm sie mit Lücken.", "Trotzdem übernehmen")) { fehler.clear(); return malen(); }
      const z = stufe(), f = Math.min(k / geo.feinheit(quelle, z), 5000 / Math.max(w, hh)), b = Math.round(w * f), t = Math.round(hh * f), q = quelle;
      const o = new OffscreenCanvas(b, t), x = o.getContext("2d");
      x.fillStyle = "#fff"; x.fillRect(0, 0, b, t); x.imageSmoothingQuality = "high";
      kachelnAuf(x, f, z);
      const px = k * w / b, lageB = [cx - w / 2 * k, cy + hh / 2 * k, px], [lat] = mitte();
      nehmen.disabled = true; wurzel.inert = true;
      try {
        const { daten, ext } = await alsBild(o, .93, !q.wms);
        const blatt = neuerPlan({ name: ort || "Karte", image_ext: ext, width: b, height: t, m_per_px: geo.boden(lat, px), scale_source: "aus der Karte", attribution: q.quelle, geo: lageB });
        info.dataset.fest = 1; info.textContent = "Gebäudeumrisse werden geladen …";
        let ohne = "";
        const [s, west] = geo.her(lageB[0], lageB[1] - t * px), [n, ost] = geo.her(lageB[0] + b * px, lageB[1]);
        for (const u of D.umrisse) {
          try {
            const r = await netz(`${u}?data=${encodeURIComponent(geo.umrissAbfrage([s, west, n, ost]))}`, AbortSignal.timeout(20000));
            blatt.obstacles = geo.umrisse(await r.json(), lageB).map(([p, hoehe, loecher]) => ({ ...neuesHindernis("building", p, ""), height: hoehe, holes: loecher }));
            if (blatt.obstacles.length && !blatt.attribution.includes("OpenStreetMap")) blatt.attribution += ", Gebäude © OpenStreetMap-Mitwirkende";
            ohne = "";
            break;
          } catch { ohne = "Gebäudeumrisse sind gerade nicht abrufbar. Zeichne die Gebäude selbst ein."; }
        }
        schluss({ blatt, daten, anschrift: ort, ohne });
      } catch { sag("Der Ausschnitt lässt sich nicht speichern."); } finally { wurzel.inert = false; nehmen.disabled = false; delete info.dataset.fest; }
    }
    if (anschrift) finden();
  });
}
