// ZIP lesen und schreiben, soweit Projektdateien es brauchen (buildwatch/store.py)
const TAFEL = Uint32Array.from({ length: 256 }, (_, n) => { for (let k = 0; k < 8; k++) n = n & 1 ? 0xedb88320 ^ (n >>> 1) : n >>> 1; return n; });
export function crc32(b) {
  let c = ~0;
  for (let i = 0; i < b.length; i++) c = TAFEL[(c ^ b[i]) & 255] ^ (c >>> 8);
  return ~c >>> 0;
}
const durch = async (b, strom) => new Uint8Array(await new Response(new Blob([b]).stream().pipeThrough(strom)).arrayBuffer());
const MAX = 400 << 20; // je Eintrag, entpackt

export async function lesen(b) {
  const v = new DataView(b.buffer, b.byteOffset, b.byteLength), kaputt = () => new Error("Die Datei ist beschädigt oder keine BuildWatch-Projektdatei.");
  let e = b.length - 22;
  while (e >= 0 && v.getUint32(e, true) !== 0x06054b50) e--;
  if (e < 0) throw kaputt();
  const out = new Map();
  try {
    let p = v.getUint32(e + 16, true);
    for (let n = v.getUint16(e + 10, true); n > 0; n--) {
      if (v.getUint32(p, true) !== 0x02014b50) throw kaputt();
      const art = v.getUint16(p + 10, true), crc = v.getUint32(p + 16, true), klein = v.getUint32(p + 20, true), gross = v.getUint32(p + 24, true);
      const nl = v.getUint16(p + 28, true), ort = v.getUint32(p + 42, true), name = new TextDecoder().decode(b.subarray(p + 46, p + 46 + nl));
      p += 46 + nl + v.getUint16(p + 30, true) + v.getUint16(p + 32, true);
      if (gross > MAX) throw new Error("Die Datei enthält ungewöhnlich große Daten und wird nicht geöffnet.");
      const ab = ort + 30 + v.getUint16(ort + 26, true) + v.getUint16(ort + 28, true), roh = b.subarray(ab, ab + klein);
      const d = art === 0 ? roh.slice() : art === 8 ? await durch(roh, new DecompressionStream("deflate-raw")) : null;
      if (!d || d.length !== gross || crc32(d) !== crc) throw kaputt();
      out.set(name, d);
    }
  } catch (x) {
    throw x instanceof RangeError || x instanceof TypeError ? kaputt() : x;
  }
  return out;
}

export async function schreiben(eintraege) {
  const teile = [], ende = [];
  let ort = 0;
  for (const [name, d] of eintraege) {
    const n = new TextEncoder().encode(name), packen = name.endsWith(".json"), k = packen ? await durch(d, new CompressionStream("deflate-raw")) : d;
    const kopf = (len, sig) => { const v = new DataView(new ArrayBuffer(len)); v.setUint32(0, sig, true); return v; };
    const feld = (v, o) => { // gemeinsamer Teil beider Köpfe
      v.setUint16(o, 20, true); v.setUint16(o + 2, 0x800, true); v.setUint16(o + 4, packen ? 8 : 0, true); v.setUint16(o + 8, 33, true);
      v.setUint32(o + 10, crc32(d), true); v.setUint32(o + 14, k.length, true); v.setUint32(o + 18, d.length, true); v.setUint16(o + 22, n.length, true);
    };
    const a = kopf(30, 0x04034b50), z = kopf(46, 0x02014b50);
    feld(a, 4); z.setUint16(4, 20, true); feld(z, 6); z.setUint32(42, ort, true);
    teile.push(new Uint8Array(a.buffer), n, k);
    ende.push(new Uint8Array(z.buffer), n);
    ort += 30 + n.length + k.length;
  }
  const lang = ende.reduce((s, x) => s + x.length, 0), v = new DataView(new ArrayBuffer(22));
  v.setUint32(0, 0x06054b50, true); v.setUint16(8, ende.length / 2, true); v.setUint16(10, ende.length / 2, true); v.setUint32(12, lang, true); v.setUint32(16, ort, true);
  return new Blob([...teile, ...ende, new Uint8Array(v.buffer)], { type: "application/octet-stream" });
}
