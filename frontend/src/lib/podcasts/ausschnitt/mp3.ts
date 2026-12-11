// Ausschnitt aus einer MP3 ohne Neukodierung (RAD-172): Kopf lesen (ID3, erster Rahmen, Xing/Info/VBRI), die Stelle in
// Bytes rechnen und an Rahmengrenzen schneiden. Rein, ohne Netz; Basic lädt damit nur den Teil, den es braucht.
// MP3 ist eine Folge selbstständiger Rahmen (je 1152 Proben bei MPEG-1, 576 bei MPEG-2 und 2.5); ein Schnitt an einer
// Rahmengrenze ergibt wieder eine abspielbare Datei.

/** ein Rahmen der Schicht III */
export interface Rahmen {
  mpeg1: boolean;
  /** Kennbits der Fassung (3 MPEG-1, 2 MPEG-2, 0 MPEG-2.5) und der Abtastrate; gleich in jedem Rahmen der Datei */
  kennung: number;
  kbps: number;
  rate: number;
  /** Länge in Bytes */
  laenge: number;
  proben: number;
  mono: boolean;
}

export interface Mp3Kopf {
  /** Byte des ersten Rahmens (hinter ID3) */
  start: number;
  rahmen: Rahmen;
  /** wechselnde Bitrate (Xing statt Info) */
  vbr: boolean;
  /** Bytes der Tonspur und Dauer in Sekunden aus Xing oder VBRI */
  daten?: number;
  dauer?: number;
  /** 100 Stützstellen Anteil der Zeit zu Anteil der Bytes (je 0 bis 255) aus Xing */
  toc?: number[];
}

const KBPS_1 = [0, 32, 40, 48, 56, 64, 80, 96, 112, 128, 160, 192, 224, 256, 320];
const KBPS_2 = [0, 8, 16, 24, 32, 40, 48, 56, 64, 80, 96, 112, 128, 144, 160];
const RATEN: Record<number, number[]> = { 3: [44100, 48000, 32000], 2: [22050, 24000, 16000], 0: [11025, 12000, 8000] };

/** Rahmenkopf an Byte o, null wenn dort keiner beginnt */
export function rahmenLesen(b: Uint8Array, o: number): Rahmen | null {
  if (o + 4 > b.length || b[o] !== 0xff || (b[o + 1] & 0xe0) !== 0xe0) return null;
  const fassung = (b[o + 1] >> 3) & 3;
  const schicht = (b[o + 1] >> 1) & 3;
  const bi = b[o + 2] >> 4;
  const ri = (b[o + 2] >> 2) & 3;
  if (fassung === 1 || schicht !== 1 || bi === 0 || bi === 15 || ri === 3) return null;
  const mpeg1 = fassung === 3;
  const kbps = (mpeg1 ? KBPS_1 : KBPS_2)[bi];
  const rate = RATEN[fassung][ri];
  const laenge = Math.floor(((mpeg1 ? 144 : 72) * kbps * 1000) / rate) + ((b[o + 2] >> 1) & 1);
  return { mpeg1, kennung: (fassung << 2) | ri, kbps, rate, laenge, proben: mpeg1 ? 1152 : 576, mono: b[o + 3] >> 6 === 3 };
}

/** ein Rahmen, dem (soweit gelesen) ein passender folgt: schützt vor zufälligen 0xFF im Ton */
function rahmenSicher(b: Uint8Array, o: number, kennung?: number): Rahmen | null {
  const r = rahmenLesen(b, o);
  if (!r || (kennung !== undefined && r.kennung !== kennung)) return null;
  const n = o + r.laenge;
  if (n + 4 > b.length) return r;
  const folgend = rahmenLesen(b, n);
  return folgend && folgend.kennung === r.kennung ? r : null;
}

/** Byte hinter dem ID3-Kopf am Anfang der Datei (0 ohne); große Titelbilder machen ihn mehrere hundert KB lang */
export function id3Ende(b: Uint8Array): number {
  if (b.length < 10 || b[0] !== 0x49 || b[1] !== 0x44 || b[2] !== 0x33) return 0;
  const groesse = ((b[6] & 127) << 21) | ((b[7] & 127) << 14) | ((b[8] & 127) << 7) | (b[9] & 127);
  return 10 + groesse + (b[5] & 0x10 ? 10 : 0);
}

const u32 = (b: Uint8Array, o: number) => ((b[o] << 24) | (b[o + 1] << 16) | (b[o + 2] << 8) | b[o + 3]) >>> 0;
const text = (b: Uint8Array, o: number, n: number) => String.fromCharCode(...b.subarray(o, o + n));

/** Kopf aus gelesenen Bytes der Datei; null, wenn darin kein MP3-Rahmen beginnt. versatz: das Stück beginnt an diesem
 *  Byte der Datei (hinter einem ID3-Kopf, der länger war als das erste Stück); start zählt dann ab Dateianfang. */
export function kopfLesen(b: Uint8Array, versatz = 0): Mp3Kopf | null {
  let o = versatz ? 0 : id3Ende(b);
  const grenze = Math.min(b.length - 4, o + 16384);
  let rahmen: Rahmen | null = null;
  for (; o < grenze; o++) if ((rahmen = rahmenSicher(b, o))) break;
  if (!rahmen) return null;
  const kopf: Mp3Kopf = { start: versatz + o, rahmen, vbr: false };
  const seite = rahmen.mpeg1 ? (rahmen.mono ? 17 : 32) : (rahmen.mono ? 9 : 17);
  const x = o + 4 + seite;
  const zeichen = text(b, x, 4);
  if (zeichen === "Xing" || zeichen === "Info") {
    kopf.vbr = zeichen === "Xing";
    const flaggen = u32(b, x + 4);
    let p = x + 8;
    if (flaggen & 1) { kopf.dauer = (u32(b, p) * rahmen.proben) / rahmen.rate; p += 4; }
    if (flaggen & 2) { kopf.daten = u32(b, p); p += 4; }
    if (flaggen & 4 && p + 100 <= b.length) kopf.toc = Array.from(b.subarray(p, p + 100));
  } else if (text(b, o + 36, 4) === "VBRI") {
    kopf.vbr = true;
    kopf.daten = u32(b, o + 36 + 10);
    kopf.dauer = (u32(b, o + 36 + 14) * rahmen.proben) / rahmen.rate;
  }
  return kopf;
}

/** Byte, an dem die Sekunde s liegt (ungefähr; der Schnitt sucht danach die Rahmengrenze). Gesamtgröße und Dauer aus dem
 *  Feed helfen bei wechselnder Bitrate ohne Stützstellen. */
export function bytePosition(k: Mp3Kopf, s: number, gesamt: { bytes?: number; dauer?: number } = {}): number {
  const sek = Math.max(0, s);
  if (k.toc && k.daten && k.dauer) {
    const p = Math.min(99.999, (sek / k.dauer) * 100);
    const i = Math.floor(p);
    const a = k.toc[i];
    const z = i < 99 ? k.toc[i + 1] : 256;
    return k.start + Math.round(((a + (z - a) * (p - i)) / 256) * k.daten);
  }
  if (k.vbr) {
    const bytes = k.daten ?? (gesamt.bytes ? gesamt.bytes - k.start : undefined);
    const dauer = k.dauer ?? gesamt.dauer;
    if (bytes && dauer) return k.start + Math.round((bytes * Math.min(sek, dauer)) / dauer);
  }
  return k.start + Math.round(sek * k.rahmen.kbps * 125);
}

/** Aus einem gelesenen Stück die ganzen Rahmen derselben Art: vorn bis zur ersten sicheren Grenze, hinten ohne den
 *  angeschnittenen letzten. Leer, wenn keiner darin liegt. */
export function rahmenSchneiden(teil: Uint8Array, art: Rahmen): Uint8Array<ArrayBuffer> {
  let o = 0;
  while (o < teil.length - 4 && !rahmenSicher(teil, o, art.kennung)) o++;
  const anfang = o;
  let ende = anfang;
  for (let r = rahmenLesen(teil, o); r && r.kennung === art.kennung && o + r.laenge <= teil.length; r = rahmenLesen(teil, o)) {
    o += r.laenge;
    ende = o;
  }
  return teil.slice(anfang, ende);
}
