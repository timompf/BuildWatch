// Ablage auf dem Gerät: Projekte und ihre Bilder getrennt, damit jede Änderung schnell gesichert ist.
let db = null;
const auf = () => db ??= new Promise((ja, nein) => {
  const r = indexedDB.open("buildwatch", 1);
  r.onupgradeneeded = () => { r.result.createObjectStore("projekte", { keyPath: "id" }); r.result.createObjectStore("bilder"); };
  r.onsuccess = () => ja(r.result);
  r.onerror = () => { db = null; nein(r.error); };
});
async function tun(art, fn) {
  const t = (await auf()).transaction(["projekte", "bilder"], art), aus = fn(t.objectStore("projekte"), t.objectStore("bilder"));
  return new Promise((ja, nein) => { t.oncomplete = () => ja(aus?.result); t.onerror = t.onabort = () => nein(t.error); });
}
const alle = id => IDBKeyRange.bound(`${id}/`, `${id}/\uffff`);

export const liste = () => tun("readonly", p => p.getAll());
export async function laden(id) {
  const satz = await tun("readonly", p => p.get(id)), namen = await tun("readonly", (_, b) => b.getAllKeys(alle(id))), daten = await tun("readonly", (_, b) => b.getAll(alle(id)));
  return { satz, dateien: new Map(namen.map((n, i) => [n.slice(id.length + 1), daten[i]])) };
}
/** `dateien`: nur neue Bilder. `ganz`: vorhandene Bilder vorher entfernen. */
export const sichern = (satz, dateien = new Map(), ganz = false) => tun("readwrite", (p, b) => {
  if (ganz) b.delete(alle(satz.id));
  p.put(satz);
  for (const [n, d] of dateien) b.put(d, `${satz.id}/${n}`);
});
export const loeschen = id => tun("readwrite", (p, b) => { p.delete(id); b.delete(alle(id)); });
