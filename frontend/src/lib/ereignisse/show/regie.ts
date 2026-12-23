// Drehbuch der Silvestershow (RAD-198), reine Rechnung: welche Salve wann zündet. Zeiten in Sekunden, 0 ist der große
// Moment, davor negativ. Dieselbe Saat ergibt immer dieselbe Show, also auf allen Geräten im Haus dieselbe.

/** Bauarten der Salven, wie im Shader (feuerwerk-licht.js) */
export const ART = {
  rakete: 0, pfingstrose: 1, chrysantheme: 2, ring: 3, weide: 4, palme: 5, kreuzer: 6, blinker: 7, herz: 8, spirale: 9, schrift: 10, faecher: 11, wasserfall: 12,
} as const;
export type Art = keyof typeof ART;
export type Farbe = readonly [number, number, number];

export interface Salve {
  /** Zündung, bezogen auf den großen Moment */
  zeit: number;
  art: Art;
  /** Ort im Bild: x von -1 (links) bis 1, y von 0 (über den Dächern) bis 1 (oben) */
  x: number;
  y: number;
  /** Entfernung */
  z: number;
  farbe: Farbe;
  /** Farbe gegen Ende */
  spaeter: Farbe;
  kraft: number;
  teilchen: number;
  dauer: number;
  saat: number;
  /** nur Schrift */
  text?: string;
  /** Höhe der Schrift, 1 füllt den Himmel */
  hoehe?: number;
  /** Lautstärke des Knalls, 0 stumm */
  knall: number;
  /** wie stark das Bild wackelt */
  ruck: number;
}

const URHEBER = "Created by HalloWelt42";
export const VORSPIEL_S = 60;
export const SHOW_S = 60;
const STEIGEN_S = 1.35;

const GOLD: Farbe = [1, .58, .16], SILBER: Farbe = [.82, .9, 1], ROT: Farbe = [1, .07, .05], GRUEN: Farbe = [.08, 1, .2], BLAU: Farbe = [.1, .28, 1],
  VIOLETT: Farbe = [.62, .1, 1], ROSA: Farbe = [1, .12, .5], TUERKIS: Farbe = [.05, .9, .85], ORANGE: Farbe = [1, .3, .04];
const BUNT = [ROT, GRUEN, BLAU, VIOLETT, ROSA, TUERKIS, ORANGE, GOLD, SILBER];

/** Grundwerte je Bauart: Kraft, Teilchen, Dauer */
const WERTE: Record<Art, [number, number, number]> = {
  rakete: [0, 110, STEIGEN_S + .5], pfingstrose: [25, 1100, 2.5], chrysantheme: [29, 950, 3], ring: [26, 760, 2.5], weide: [18, 720, 5], palme: [24, 480, 3.1],
  kreuzer: [21, 720, 2.6], blinker: [19, 850, 3.6], herz: [21, 620, 2.7], spirale: [28, 1100, 2.8], schrift: [0, 3000, 1.25], faecher: [30, 900, 2.6], wasserfall: [60, 1500, 6],
};

export function zufall(saat: number): () => number {
  let a = saat >>> 0;
  return () => {
    a = (a + 0x6d2b79f5) >>> 0;
    let t = Math.imul(a ^ (a >>> 15), 1 | a);
    t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t;
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
}

class Drehbuch {
  readonly salven: Salve[] = [];
  constructor(readonly w: () => number) {}

  aus<T>(liste: readonly T[]): T { return liste[Math.floor(this.w() * liste.length) % liste.length]; }
  zwischen(a: number, b: number): number { return a + this.w() * (b - a); }

  /** eine Salve ohne Aufstieg */
  zuenden(zeit: number, art: Art, teil: Partial<Salve> = {}): void {
    const [kraft, teilchen, dauer] = WERTE[art], farbe = teil.farbe ?? (art === "weide" ? GOLD : this.aus(BUNT));
    this.salven.push({
      zeit, art, x: this.zwischen(-.85, .85), y: this.zwischen(.34, .86), z: this.zwischen(48, 82), farbe, spaeter: farbe,
      kraft: kraft * this.zwischen(.85, 1.15), teilchen, dauer, saat: Math.floor(this.w() * 4096), knall: .7, ruck: .12, ...teil,
    });
  }

  /** Rakete steigt und zündet zur genannten Zeit */
  rakete(zeit: number, art: Art, teil: Partial<Salve> = {}): void {
    this.zuenden(zeit, art, teil);
    const s = this.salven[this.salven.length - 1];
    this.salven.push({ ...s, zeit: zeit - STEIGEN_S, art: "rakete", farbe: GOLD, spaeter: GOLD, kraft: STEIGEN_S, teilchen: WERTE.rakete[1], dauer: WERTE.rakete[2], knall: .12, ruck: 0 });
  }

  /** Kometenfächer von einem Schiff vor der Stadt */
  faecher(zeit: number, x: number, teil: Partial<Salve> = {}): void {
    this.zuenden(zeit, "faecher", { x, y: 0, z: 58, knall: .35, ruck: .04, ...teil });
  }
}

/** ruhiger Himmel, solange es noch dauert: alle paar Sekunden eine einzelne Rakete, weit weg */
export function ruhig(von: number, bis: number): Salve[] {
  const takt = 4.2, d: Salve[] = [];
  for (let i = Math.floor(von / takt) - 1; i <= Math.floor(bis / takt); i++) {
    const b = new Drehbuch(zufall(i * 7919 + 17));
    b.rakete(i * takt + b.zwischen(1.4, 4), b.aus(["pfingstrose", "chrysantheme", "weide", "ring", "palme"] as const), { z: b.zwischen(80, 120), y: b.zwischen(.12, .42), knall: .16, ruck: 0 });
    d.push(...b.salven.filter((s) => s.zeit > von && s.zeit <= bis));
  }
  return d;
}

/** Vorspiel der letzten Minute und die Show danach. `text` schreibt sich in den Himmel (das Jahr oder der Name) */
export function drehbuch(text: string, saat = 2027): Salve[] {
  const d = new Drehbuch(zufall(saat)), { w } = d;

  // Vorspiel: immer dichter, alle zehn Sekunden Fächer von den Schiffen
  for (let t = -57; t < -10.5; t += 2.6 - 1.9 * ((t + 57) / 47)) d.rakete(t, d.aus(["pfingstrose", "chrysantheme", "ring", "palme", "kreuzer", "blinker"] as const), { y: d.zwischen(.3, .9), knall: .45, spaeter: d.aus(BUNT) });
  for (const t of [-50, -40, -30, -20]) for (const x of [-.8, 0, .8]) d.faecher(t, x, { farbe: d.aus(BUNT), spaeter: GOLD });
  // die letzten zehn: jede Sekunde schreibt sich aus Funken in den Himmel, dazu Fächer, die von außen zur Mitte rücken
  for (let n = 10; n >= 1; n--) {
    const f = BUNT[(10 - n) % BUNT.length], rand = .12 + .085 * n;
    d.zuenden(-n, "schrift", { text: String(n), x: 0, y: .58, z: 60, farbe: f, spaeter: SILBER, knall: .8 + .04 * (10 - n), ruck: .25 + .05 * (10 - n), kraft: 1 });
    for (const x of [-rand, rand]) d.faecher(-n, x, { farbe: f, spaeter: GOLD, dauer: 1.7, teilchen: 420, kraft: 22 + (10 - n) * 1.2, knall: 0 });
  }

  // der große Moment: alles zugleich
  d.zuenden(0, "schrift", { text, x: 0, y: .66, z: 60, farbe: GOLD, spaeter: SILBER, teilchen: 4096, dauer: 11, kraft: 1, knall: 1.6, ruck: 1 });
  for (let i = 0; i < 9; i++) d.zuenden(i * .045, i % 2 ? "chrysantheme" : "pfingstrose", { x: -.96 + i * .24, y: .26 + .42 * Math.sin((i / 8) * Math.PI), z: 70, kraft: 31, teilchen: 1300, farbe: BUNT[i], spaeter: GOLD, knall: i % 3 ? 0 : 1.2, ruck: .4 });
  for (const x of [-.9, -.45, 0, .45, .9]) d.faecher(.1, x, { kraft: 38, teilchen: 1300, farbe: GOLD, spaeter: ROT, dauer: 3.4 });
  for (let t = 1, i = 0; t < 9.6; t += .2, i++) d.rakete(t, d.aus(["pfingstrose", "chrysantheme", "ring", "kreuzer", "blinker", "palme"] as const), { spaeter: d.aus(BUNT), x: (i % 2 ? -1 : 1) * d.zwischen(.42, .98) });
  for (let t = 2; t < 10; t += 1.6) for (const x of [-.7, .7]) d.faecher(t, x, { farbe: d.aus(BUNT), spaeter: GOLD });

  // Goldregen: Weiden und ein Wasserfall über die ganze Breite
  d.zuenden(10.5, "wasserfall", { x: 0, y: .2, z: 58, farbe: GOLD, spaeter: ORANGE, teilchen: 5000, knall: .3, dauer: 7.5 });
  for (let t = 10.8; t < 17.4; t += .55) d.rakete(t, "weide", { y: d.zwischen(.55, .95), kraft: d.zwischen(17, 22) });

  // Formen: Herzen, Ringe, Spiralen, Palmen
  for (let i = 0; i < 5; i++) d.rakete(18.6 + i * .3, "herz", { x: -.72 + i * .36, y: .62 + .2 * (i % 2), farbe: i % 2 ? ROSA : ROT, spaeter: ROSA, z: 62 });
  for (let t = 18.4; t < 21; t += .5) for (const x of [-.95, .95]) d.rakete(t, "pfingstrose", { x, y: d.zwischen(.2, .5), farbe: ROSA, spaeter: ROT, z: 84 });
  for (let t = 20.6; t < 27.4; t += .24) d.rakete(t, d.aus(["ring", "spirale", "palme", "spirale", "ring"] as const), { spaeter: d.aus(BUNT) });

  // Fächerbatterie im Lauf von links nach rechts und zurück, darüber Kreuzer
  for (let i = 0; i < 26; i++) { const x = Math.asin(Math.sin(i * .42)) / 1.571; d.faecher(27.6 + i * .24, x * .9, { teilchen: 420, farbe: BUNT[i % BUNT.length], spaeter: SILBER, dauer: 2, kraft: 33, knall: .3 }); }
  for (let t = 28; t < 35; t += .34) d.rakete(t, "kreuzer", { spaeter: SILBER, y: d.zwischen(.6, .95) });

  // Knistern: silberne Blinker
  for (let t = 35.4; t < 41.8; t += .23) d.rakete(t, w() < .7 ? "blinker" : "chrysantheme", { farbe: w() < .6 ? SILBER : d.aus(BUNT), spaeter: SILBER });

  // Finale: immer dichter, dann ein letzter goldener Schlag über den ganzen Himmel
  for (let t = 42; t < 53.4; t += .24 - .13 * ((t - 42) / 11.4)) d.rakete(t, d.aus(["pfingstrose", "chrysantheme", "ring", "kreuzer", "blinker", "palme", "spirale"] as const), { spaeter: d.aus(BUNT), kraft: d.zwischen(22, 31), knall: .8, ruck: .2 });
  for (let t = 46; t < 53; t += 1) for (const x of [-.9, -.3, .3, .9]) d.faecher(t, x, { farbe: d.aus(BUNT), spaeter: GOLD, kraft: 34, dauer: 2.2, teilchen: 500 });
  for (let i = 0; i < 9; i++) d.zuenden(54.2 + i * .05, "weide", { x: -.92 + i * .23, y: .55 + .4 * Math.sin((i / 8) * Math.PI), z: 64, kraft: 30, teilchen: 1100, dauer: 5.6, farbe: GOLD, spaeter: SILBER, knall: i % 3 ? 0 : 1.6, ruck: .8 });
  // einmal zum Schluss, unter dem Goldregen
  d.zuenden(55.1, "schrift", { text: URHEBER, x: 0, y: .19, z: 60, farbe: SILBER, spaeter: GOLD, teilchen: 4096, dauer: 4.8, kraft: 1, hoehe: .36, knall: .5, ruck: .1 });
  return d.salven.sort((a, b) => a.zeit - b.zeit);
}
