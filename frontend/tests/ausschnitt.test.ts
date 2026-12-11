// Ausschnitt als Audiodatei (RAD-172): MP3-Kopf, Stelle in Bytes, Schnitt an Rahmengrenzen und die Browserquelle
// mit einem nachgestellten Server (Range, Sperre, falsches Format). Die Rahmen sind künstlich: MPEG-1 Schicht III,
// 128 kbit/s, 44,1 kHz, 417 Bytes je Rahmen.
import { describe, expect, it } from "vitest";
import { bytePosition, kopfLesen, rahmenLesen, rahmenSchneiden } from "../src/lib/podcasts/ausschnitt/mp3";
import { BrowserAusschnitt } from "../src/lib/podcasts/ausschnitt/browser";

const RAHMEN = 417;

function rahmen(fuellung = 0): Uint8Array {
  const r = new Uint8Array(RAHMEN).fill(fuellung);
  r.set([0xff, 0xfb, 0x90, 0x64]);
  return r;
}

function id3(nutzlast = 20): Uint8Array {
  const b = new Uint8Array(10 + nutzlast);
  b.set([0x49, 0x44, 0x33, 3, 0, 0, (nutzlast >> 21) & 127, (nutzlast >> 14) & 127, (nutzlast >> 7) & 127, nutzlast & 127]);
  return b;
}

function verbinden(...teile: Uint8Array[]): Uint8Array {
  const alles = new Uint8Array(teile.reduce((s, t) => s + t.length, 0));
  let o = 0;
  for (const t of teile) { alles.set(t, o); o += t.length; }
  return alles;
}

/** Datei aus ID3 und n Rahmen; jeder Rahmen trägt seine Nummer als Füllung, so lässt sich nachzählen */
function datei(n: number, vorn: Uint8Array[] = [id3()]): Uint8Array {
  return verbinden(...vorn, ...Array.from({ length: n }, (_, i) => rahmen(i % 200 + 1)));
}

function xingRahmen(rahmenZahl: number, bytes: number, toc: number[]): Uint8Array {
  const r = rahmen(0);
  const x = 4 + 32;
  r.set([0x58, 0x69, 0x6e, 0x67], x);
  const u32 = (o: number, v: number) => r.set([v >>> 24, (v >>> 16) & 255, (v >>> 8) & 255, v & 255], o);
  u32(x + 4, 7);
  u32(x + 8, rahmenZahl);
  u32(x + 12, bytes);
  r.set(toc, x + 16);
  return r;
}

describe("MP3-Kopf und Stelle", () => {
  it("findet den ersten Rahmen hinter ID3 und liest Bitrate und Länge", () => {
    const k = kopfLesen(datei(10))!;
    expect(k.start).toBe(30);
    expect(k.rahmen).toMatchObject({ mpeg1: true, kbps: 128, rate: 44100, laenge: RAHMEN, proben: 1152 });
    expect(k.vbr).toBe(false);
  });

  it("gleichbleibende Bitrate: 16000 Bytes je Sekunde bei 128 kbit/s", () => {
    const k = kopfLesen(datei(10))!;
    expect(bytePosition(k, 60)).toBe(30 + 960000);
  });

  it("wechselnde Bitrate mit Stützstellen: rechnet über die Tabelle", () => {
    const toc = Array.from({ length: 100 }, (_, i) => Math.round(i * 2.56));
    const k = kopfLesen(verbinden(id3(), xingRahmen(3828, 1_000_000, toc), ...Array.from({ length: 5 }, () => rahmen(1))))!;
    expect(k.vbr).toBe(true);
    expect(k.dauer).toBeCloseTo(3828 * 1152 / 44100, 3);
    expect(bytePosition(k, k.dauer! / 2)).toBeCloseTo(30 + 500_000, -3);
  });

  it("kein MP3: null", () => {
    expect(kopfLesen(new TextEncoder().encode("....ftypM4A " + "x".repeat(2000)))).toBeNull();
  });

  it("schneidet an Rahmengrenzen, vorn und hinten angeschnittene Rahmen fallen weg", () => {
    const d = datei(20);
    const art = rahmenLesen(d, 30)!;
    const teil = rahmenSchneiden(d.slice(30 + 3 * RAHMEN + 100, 30 + 9 * RAHMEN + 50), art);
    expect(teil.length).toBe(5 * RAHMEN);
    expect([teil[0], teil[1], teil[4]]).toEqual([0xff, 0xfb, 5]);
  });
});

function server(d: Uint8Array, art: "gut" | "ohne-range" | "gesperrt" = "gut"): typeof fetch {
  return (async (_adresse: string | URL | Request, init?: RequestInit) => {
    if (art === "gesperrt") throw new TypeError("Failed to fetch");
    const range = new Headers(init?.headers).get("Range")!;
    const [von, bis] = range.replace("bytes=", "").split("-").map(Number);
    if (art === "ohne-range") return new Response(d, { status: 200 });
    return new Response(d.slice(von, bis + 1), { status: 206 });
  }) as typeof fetch;
}

const FOLGE = { id: 1, adresse: "https://audio.test/f.mp3", dauer: 0, groesse: 0 };

describe("Ausschnitt im Browser", () => {
  it("prüft vorab und schneidet den Abschnitt aus dem Teilstück", async () => {
    const d = datei(400);
    const q = new BrowserAusschnitt(server(d));
    expect(await q.pruefen(FOLGE)).toBeNull();
    const anteile: number[] = [];
    const a = await q.schneiden(FOLGE, 1, 3, (x) => anteile.push(x));
    const b = new Uint8Array(await a.daten.arrayBuffer());
    expect(a.endung).toBe("mp3");
    expect(b.length % RAHMEN).toBe(0);
    // 2 Sekunden bei 128 kbit/s sind etwa 76,6 Rahmen; dazu bis zu zwei Rahmen Zugabe
    expect(b.length / RAHMEN).toBeGreaterThanOrEqual(76);
    expect(b.length / RAHMEN).toBeLessThanOrEqual(79);
    expect(anteile.at(-1)).toBe(1);
  });

  it("ID3-Kopf länger als das erste Stück (großes Titelbild): liest dahinter nach", async () => {
    const d = verbinden(id3(200000), ...Array.from({ length: 400 }, (_, i) => rahmen(i % 200 + 1)));
    const q = new BrowserAusschnitt(server(d));
    expect(await q.pruefen(FOLGE)).toBeNull();
    const b = new Uint8Array(await (await q.schneiden(FOLGE, 1, 2, () => {})).daten.arrayBuffer());
    expect([b[0], b[1]]).toEqual([0xff, 0xfb]);
    expect(b.length % RAHMEN).toBe(0);
  });

  it("Server sperrt fremde Seiten: Grenze server", async () => {
    expect(await new BrowserAusschnitt(server(datei(5), "gesperrt")).pruefen(FOLGE)).toBe("server");
  });

  it("kein MP3: Grenze format", async () => {
    const m4a = new TextEncoder().encode("....ftypM4A " + "x".repeat(70000));
    expect(await new BrowserAusschnitt(server(m4a)).pruefen(FOLGE)).toBe("format");
  });

  it("Server ohne Teilstücke: klarer Fehler statt der ganzen Datei", async () => {
    const q = new BrowserAusschnitt(server(datei(400), "ohne-range"));
    await expect(q.schneiden(FOLGE, 1, 3, () => {})).rejects.toThrow("keine Teilstücke");
  });
});
