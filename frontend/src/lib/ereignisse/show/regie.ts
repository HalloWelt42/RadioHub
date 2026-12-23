// Drehbuch der Silvestershow (RAD-198), reine Rechnung: welche Salve wann zündet. Zeiten in Sekunden, 0 ist der große
// Moment, davor negativ. Dieselbe Saat ergibt immer dieselbe Show, also auf allen Geräten im Haus dieselbe.

/** Bauarten der Salven, wie im Shader (feuerwerk-licht.js) */
export const ART = {
  rakete: 0, pfingstrose: 1, chrysantheme: 2, ring: 3, weide: 4, palme: 5, kreuzer: 6, blinker: 7, herz: 8, spirale: 9, schrift: 10, faecher: 11, wasserfall: 12,
  knaller: 13, heuler: 14, doppel: 15,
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
  /** nur Raketen: heult beim Steigen, statt zu zischen */
  pfeift?: boolean;
}

const URHEBER = "Created by HalloWelt42";
export const VORSPIEL_S = 60;
/** kürzeste Show; längere füllen die Zeit zwischen Auftakt und Finale mit Akten */
export const SHOW_S = 60;
const STEIGEN_S = 1.35, HEULEN_S = 1.9, AUFTAKT_S = 42, FINALE_S = SHOW_S - AUFTAKT_S, AKT_S = [18, 30] as const;

const GOLD: Farbe = [1, .58, .16], SILBER: Farbe = [.82, .9, 1], ROT: Farbe = [1, .07, .05], GRUEN: Farbe = [.08, 1, .2], BLAU: Farbe = [.1, .28, 1],
  VIOLETT: Farbe = [.62, .1, 1], ROSA: Farbe = [1, .12, .5], TUERKIS: Farbe = [.05, .9, .85], ORANGE: Farbe = [1, .3, .04];
const BUNT = [ROT, GRUEN, BLAU, VIOLETT, ROSA, TUERKIS, ORANGE, GOLD, SILBER];

/** Grundwerte je Bauart: Kraft, Teilchen, Dauer */
const WERTE: Record<Art, [number, number, number]> = {
  rakete: [0, 110, STEIGEN_S + .5], pfingstrose: [25, 1100, 2.5], chrysantheme: [29, 950, 3], ring: [26, 760, 2.5], weide: [18, 720, 5], palme: [24, 480, 3.1],
  kreuzer: [21, 720, 2.6], blinker: [19, 850, 3.6], herz: [21, 620, 2.7], spirale: [28, 1100, 2.8], schrift: [0, 3000, 1.25], faecher: [30, 900, 2.6], wasserfall: [60, 1500, 6],
  knaller: [17, 260, .6], heuler: [HEULEN_S, 300, HEULEN_S + .5], doppel: [27, 1250, 2.7],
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

  /** einfache Rakete, wie man sie von der Straße aus steigen lässt: gezündet zur genannten Zeit, mit Funkenschweif, oben ein
   *  paar Sterne oder nur ein Knall. `heulend` ist der Anteil derer, die beim Steigen heulen */
  einfach(zeit: number, heulend: number, teil: Partial<Salve> = {}): void {
    const steigt = this.zwischen(1.15, 1.95), nurKnall = this.w() < .28, pfeift = this.w() < heulend;
    this.zuenden(zeit + steigt, nurKnall ? "knaller" : this.aus(["pfingstrose", "pfingstrose", "weide", "blinker"] as const), {
      y: this.zwischen(.2, .68), z: this.zwischen(52, 84), knall: .42, ruck: .03, ...(nurKnall ? { farbe: SILBER, spaeter: GOLD } : { kraft: this.zwischen(8, 13), teilchen: 110, dauer: 1.6 }), ...teil,
    });
    const s = this.salven[this.salven.length - 1];
    this.salven.push({ ...s, zeit, art: "rakete", farbe: GOLD, spaeter: GOLD, kraft: steigt, teilchen: 260, dauer: steigt + .5, knall: pfeift ? s.knall : s.knall * .7, ruck: 0, pfeift });
  }

  /** Heuler schraubt sich pfeifend hoch und endet mit einem harten Schlag */
  heuler(zeit: number, x: number, teil: Partial<Salve> = {}): void {
    this.zuenden(zeit, "heuler", { x, y: this.zwischen(.5, .9), z: this.zwischen(50, 66), farbe: this.aus([SILBER, GRUEN, ROSA, TUERKIS, GOLD]), kraft: HEULEN_S * this.zwischen(.85, 1.15), knall: .5, ruck: 0, ...teil });
    const s = this.salven[this.salven.length - 1];
    this.zuenden(zeit + s.kraft, "knaller", { x: s.x, y: s.y, z: s.z, farbe: SILBER, knall: .75, ruck: .12 });
  }

  /** Serienknaller: harte Schläge dicht hintereinander, von `x0` nach `x1`, am Ende ein größerer */
  serie(zeit: number, anzahl: number, abstand: number, x0: number, x1: number, y: number, teil: Partial<Salve> = {}): void {
    for (let i = 0; i < anzahl; i++) {
      const x = anzahl > 1 ? i / (anzahl - 1) : .5, letzter = i === anzahl - 1;
      this.zuenden(zeit + i * abstand * this.zwischen(.8, 1.2), "knaller", { x: x0 + (x1 - x0) * x, y: y + this.zwischen(-.05, .05), z: 60, farbe: SILBER, spaeter: GOLD, knall: letzter ? 1 : .6, ruck: letzter ? .5 : .1, ...(letzter ? { kraft: 27, teilchen: 700, dauer: .9 } : {}), ...teil });
    }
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
    const wann = i * takt + b.zwischen(1.4, 4), fern = { z: b.zwischen(80, 120), y: b.zwischen(.12, .42), knall: .16, ruck: 0 };
    if (b.w() < .6) b.einfach(wann - 1.4, .4, fern); else b.rakete(wann, b.aus(["pfingstrose", "chrysantheme", "weide", "ring", "palme"] as const), fern);
    d.push(...b.salven.filter((s) => s.zeit > von && s.zeit <= bis));
  }
  return d;
}

// ═══ Akte ═══ Jeder füllt die Zeit von `a` bis `b`, dicht genug, dass der Himmel nie leer wird.
type Akt = (d: Drehbuch, a: number, b: number) => void;
const KUGELN = ["pfingstrose", "chrysantheme", "doppel"] as const;

function goldregen(d: Drehbuch, a: number, b: number): void {
  for (let t = a; t < b - 5; t += 9) d.zuenden(t, "wasserfall", { x: 0, y: .2, z: 58, farbe: GOLD, spaeter: ORANGE, teilchen: 5000, knall: .3, dauer: 7.5 });
  for (let t = a + .3; t < b; t += .55) d.rakete(t, "weide", { y: d.zwischen(.55, .95), kraft: d.zwischen(17, 22) });
  for (let t = a + 1; t < b; t += .7) d.rakete(t, "blinker", { y: d.zwischen(.35, .7), farbe: GOLD, spaeter: SILBER, z: 86, knall: .4 });
}
function herzen(d: Drehbuch, a: number, b: number): void {
  for (let t = a + .2; t < b - 1.5; t += 3) for (let i = 0; i < 5; i++) d.rakete(t + i * .3, "herz", { x: -.72 + i * .36, y: .62 + .2 * (i % 2), farbe: i % 2 ? ROSA : ROT, spaeter: ROSA, z: 62 });
  for (let t = a; t < b; t += .5) for (const x of [-.95, .95]) d.rakete(t, "pfingstrose", { x, y: d.zwischen(.2, .5), farbe: ROSA, spaeter: ROT, z: 84 });
  for (let t = a + .9; t < b; t += .6) d.rakete(t, d.aus(["doppel", "ring"] as const), { x: d.zwischen(-.6, .6), farbe: d.aus([SILBER, ROSA, VIOLETT]), spaeter: ROT });
}
function formen(d: Drehbuch, a: number, b: number): void {
  for (let t = a; t < b; t += .24) d.rakete(t, d.aus(["ring", "spirale", "palme", "spirale", "ring"] as const), { spaeter: d.aus(BUNT) });
}
/** Fächerbatterie im Lauf von links nach rechts und zurück, darüber Kreuzer */
function faecherlauf(d: Drehbuch, a: number, b: number): void {
  for (let i = 0; a + i * .24 < b - .9; i++) { const x = Math.asin(Math.sin(i * .42)) / 1.571; d.faecher(a + i * .24, x * .9, { teilchen: 420, farbe: BUNT[i % BUNT.length], spaeter: SILBER, dauer: 2, kraft: 33, knall: .3 }); }
  for (let t = a + .4; t < b; t += .34) d.rakete(t, "kreuzer", { spaeter: SILBER, y: d.zwischen(.6, .95) });
}
function knistern(d: Drehbuch, a: number, b: number): void {
  for (let t = a; t < b; t += .23) d.rakete(t, d.w() < .7 ? "blinker" : "chrysantheme", { farbe: d.w() < .6 ? SILBER : d.aus(BUNT), spaeter: SILBER });
}
/** Ketten harter Schläge, mal quer über den Himmel, mal dicht über den Dächern, darunter Kugeln für den Raum */
function serienknaller(d: Drehbuch, a: number, b: number): void {
  for (let t = a + .3; t < b - 2.2; t += d.zwischen(1.5, 2.3)) {
    const links = d.w() < .5 ? -1 : 1, unten = d.w() < .4;
    d.serie(t, unten ? 22 : 12, unten ? .075 : .13, -.85 * links, .85 * links, unten ? .1 : d.zwischen(.5, .85), unten ? { kraft: 9, teilchen: 120 } : {});
  }
  for (let t = a; t < b; t += .32) d.rakete(t, d.aus(KUGELN), { spaeter: d.aus([SILBER, GOLD]), z: d.zwischen(58, 92), knall: .4 });
}
/** die ganze Stadt schießt: viele einfache Raketen kreuz und quer, hier und da ein Heuler, dazwischen eine große Kugel */
function strasse(d: Drehbuch, a: number, b: number): void {
  for (let t = a; t < b - 2; t += d.zwischen(.12, .34)) d.einfach(t, .14);
  for (let t = a + 1; t < b; t += .9) d.rakete(t, d.aus(["doppel", "weide", "palme", "chrysantheme"] as const), { y: d.zwischen(.6, .95), spaeter: d.aus(BUNT), z: d.zwischen(66, 92), knall: .5 });
  for (let t = a + 3; t < b - 3; t += d.zwischen(7, 11)) d.heuler(t, d.zwischen(-.7, .7));
}
/** ruhiger Akt in zwei Farben: große Kugeln, langsam, zum Durchatmen */
function farbduett(d: Drehbuch, a: number, b: number): void {
  const f1 = d.aus(BUNT), f2 = d.aus(BUNT.filter((f) => f !== f1));
  for (let t = a, i = 0; t < b; t += .7, i++) for (const x of [-1, 1]) d.rakete(t, i % 3 ? "doppel" : "chrysantheme", { x: x * (.2 + .24 * (i % 4)), y: .45 + .13 * (i % 4), z: 60, farbe: i % 2 ? f1 : f2, spaeter: i % 2 ? f2 : f1, kraft: 30, knall: .7 });
}
/** Römische Lichter: einzelne Kometen im Wechsel von den Schiffen, darüber Weiden */
function lichterkette(d: Drehbuch, a: number, b: number): void {
  for (let t = a, i = 0; t < b; t += .3, i++) d.faecher(t, -.9 + .3 * ((i * 2) % 7), { teilchen: 300, farbe: BUNT[(i * 4) % BUNT.length], spaeter: GOLD, dauer: 2, kraft: d.zwischen(27, 40), knall: .3 });
  for (let t = a + .4; t < b; t += .5) d.rakete(t, d.aus(["weide", "palme", "blinker", "doppel"] as const), { y: d.zwischen(.6, .95) });
}
/** alles durcheinander und immer dichter */
function bunt(d: Drehbuch, a: number, b: number): void {
  for (let t = a; t < b; t += .3 - .13 * ((t - a) / (b - a))) d.rakete(t, d.aus(["pfingstrose", "doppel", "ring", "kreuzer", "blinker", "palme", "spirale", "chrysantheme"] as const), { spaeter: d.aus(BUNT) });
  for (let t = a + 3; t < b - 2.5; t += 6) d.serie(t + 2.2, 8, .1, -.5, .5, .4);
  d.heuler(a + 4, d.zwischen(-.7, .7));
}
const AKTE: readonly Akt[] = [serienknaller, strasse, goldregen, farbduett, formen, lichterkette, knistern, bunt, herzen, faecherlauf];
/** so viele Akte liegen mindestens zwischen zwei gleichen */
const ABSTAND = 5;

function akte(d: Drehbuch, von: number, bis: number): void {
  const zuletzt: Akt[] = [];
  for (let t = von; t < bis;) {
    let ende = t + d.zwischen(...AKT_S);
    if (bis - ende < AKT_S[0]) ende = bis - t < 2 * AKT_S[0] ? bis : (t + bis) / 2;       // kein Rest, der für einen Akt zu kurz ist
    const akt = zuletzt.length ? d.aus(AKTE.filter((a) => !zuletzt.includes(a))) : serienknaller;
    akt(d, t, ende);
    if (akt !== strasse) for (let u = t + d.zwischen(0, 2); u < ende - 2; u += d.zwischen(1.6, 4)) d.einfach(u, .12, { x: d.zwischen(-.97, .97) });
    zuletzt.push(akt); if (zuletzt.length > ABSTAND) zuletzt.shift();
    t = ende;
  }
}

function vorspiel(d: Drehbuch): void {
  // zuerst einfache Raketen aus der Stadt, viele davon heulen; dann große, immer dichter, alle zehn Sekunden Fächer von den Schiffen
  for (let t = -59.5; t < -12.5; t += d.zwischen(.7, 1.6)) d.einfach(t, t < -30 ? .6 : .3);
  for (let t = -44; t < -10.5; t += 2.2 - 1.5 * ((t + 44) / 34)) d.rakete(t, d.aus(["pfingstrose", "chrysantheme", "ring", "palme", "kreuzer", "blinker"] as const), { y: d.zwischen(.3, .9), knall: .45, spaeter: d.aus(BUNT) });
  for (const t of [-50, -40, -30, -20]) for (const x of [-.8, 0, .8]) d.faecher(t, x, { farbe: d.aus(BUNT), spaeter: GOLD });
  for (const [t, x] of [[-55, -.45], [-47, .5], [-46.7, .3], [-34, -.6], [-22, .55]]) d.heuler(t, x);
  // die letzten zehn: jede Sekunde schreibt sich aus Funken in den Himmel, dazu Fächer, die von außen zur Mitte rücken
  for (let n = 10; n >= 1; n--) {
    const f = BUNT[(10 - n) % BUNT.length], rand = .12 + .085 * n;
    d.zuenden(-n, "schrift", { text: String(n), x: 0, y: .58, z: 60, farbe: f, spaeter: SILBER, knall: .8 + .04 * (10 - n), ruck: .25 + .05 * (10 - n), kraft: 1 });
    for (const x of [-rand, rand]) d.faecher(-n, x, { farbe: f, spaeter: GOLD, dauer: 1.7, teilchen: 420, kraft: 22 + (10 - n) * 1.2, knall: 0 });
  }
}

/** der große Moment: alles zugleich */
function moment(d: Drehbuch, text: string): void {
  d.zuenden(0, "schrift", { text, x: 0, y: .66, z: 60, farbe: GOLD, spaeter: SILBER, teilchen: 4096, dauer: 11, kraft: 1, knall: 1.6, ruck: 1 });
  for (let i = 0; i < 9; i++) d.zuenden(i * .045, i % 2 ? "chrysantheme" : "pfingstrose", { x: -.96 + i * .24, y: .26 + .42 * Math.sin((i / 8) * Math.PI), z: 70, kraft: 31, teilchen: 1300, farbe: BUNT[i], spaeter: GOLD, knall: i % 3 ? 0 : 1.2, ruck: .4 });
  for (const x of [-.9, -.45, 0, .45, .9]) d.faecher(.1, x, { kraft: 38, teilchen: 1300, farbe: GOLD, spaeter: ROT, dauer: 3.4 });
  for (let t = 1, i = 0; t < 9.6; t += .24, i++) d.rakete(t, d.aus(["pfingstrose", "chrysantheme", "ring", "kreuzer", "blinker", "palme"] as const), { spaeter: d.aus(BUNT), x: (i % 2 ? -1 : 1) * d.zwischen(.42, .98) });
  for (let t = 2; t < 10; t += 1.6) for (const x of [-.7, .7]) d.faecher(t, x, { farbe: d.aus(BUNT), spaeter: GOLD });
  for (let t = .9; t < 10; t += d.zwischen(.35, .8)) d.einfach(t, .5);
  for (const t of [1.4, 4.4, 7.4]) d.serie(t, 14, .085, -.9, .9, .12, { kraft: 9, teilchen: 120 });
}

/** immer dichter, dann ein letzter goldener Schlag über den ganzen Himmel und einmal der Urheber */
function finale(d: Drehbuch, a: number): void {
  for (let t = 0; t < 11.4; t += .28 - .15 * (t / 11.4)) d.rakete(a + t, d.aus(["pfingstrose", "chrysantheme", "ring", "kreuzer", "blinker", "palme", "spirale", "doppel"] as const), { spaeter: d.aus(BUNT), kraft: d.zwischen(22, 31), knall: .8, ruck: .2 });
  for (let t = 4; t < 11; t += 1) for (const x of [-.9, -.3, .3, .9]) d.faecher(a + t, x, { farbe: d.aus(BUNT), spaeter: GOLD, kraft: 34, dauer: 2.2, teilchen: 500 });
  for (const x of [-.6, .6]) d.heuler(a + 1, x);
  d.serie(a + 9.6, 26, .085, -.9, .9, .3); d.serie(a + 9.6, 26, .085, .9, -.9, .7);
  for (let i = 0; i < 9; i++) d.zuenden(a + 12.2 + i * .05, "weide", { x: -.92 + i * .23, y: .55 + .4 * Math.sin((i / 8) * Math.PI), z: 64, kraft: 30, teilchen: 1100, dauer: 5.6, farbe: GOLD, spaeter: SILBER, knall: i % 3 ? 0 : 1.6, ruck: .8 });
  d.zuenden(a + 13.1, "schrift", { text: URHEBER, x: 0, y: .19, z: 60, farbe: SILBER, spaeter: GOLD, teilchen: 4096, dauer: 4.8, kraft: 1, hoehe: .36, knall: .5, ruck: .1 });
}

/** Vorspiel der letzten Minute und die Show danach, so lang wie gewünscht: Auftakt, Akte im Wechsel, Finale. `text`
 *  schreibt sich in den Himmel (das Jahr oder der Name). Bei anderer Dauer bleiben Vorspiel und Auftakt gleich */
export function drehbuch(text: string, dauer: number = SHOW_S, saat = 2027): Salve[] {
  const d = new Drehbuch(zufall(saat)), ende = Math.max(SHOW_S, dauer);
  vorspiel(d);
  moment(d, text);
  goldregen(d, 10.5, 17.4);
  herzen(d, 18.4, 20.4); formen(d, 20.6, 27.4);
  faecherlauf(d, 27.6, 35);
  serienknaller(d, 35.2, AUFTAKT_S);
  akte(d, AUFTAKT_S, ende - FINALE_S);
  finale(d, ende - FINALE_S);
  return d.salven.sort((a, b) => a.zeit - b.zeit);
}
