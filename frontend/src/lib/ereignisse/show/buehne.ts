// Bühne der Silvestershow (RAD-198): führt Drehbuch, Feuerwerk auf der Grafikkarte und Klang zusammen. Die Uhr kommt von
// außen (Rest bis zum großen Moment), damit Anzeige und Himmel dieselbe Sekunde zeigen.
import { Kern } from "../../party/licht/kern.js";
import { BAENDER, VERLAUF, WELLE } from "../../party/licht/klangbild.js";
import { feuerwerk, PLAETZE, PUNKTE, TAFELN } from "./feuerwerk-licht.js";
import { Knall } from "./knall";
import { drehbuch, ruhig, SHOW_S, VORSPIEL_S, type Salve } from "./regie";

export interface Showrahmen {
  /** ms bis zum großen Moment, danach negativ */
  rest(): number;
  /** ms, die nach dem großen Moment gefeiert wird; darf sich währenddessen ändern */
  dauer(): number;
  /** steht aus Funken am Himmel */
  text: string;
  schrift: string;
  beiVerlust(): void;
}
/** was die Show vom Lichtkern braucht (kern.js ist ungetypt) */
interface Lichtkern {
  g: { lost: Promise<unknown>; queue: { writeBuffer(puffer: unknown, ab: number, daten: Float32Array): void } }; W: number; H: number; massstab: number; gpuMs: number; blende: number; blitz: number[];
  groesse(b: number, h: number): boolean;
  bild(effekt: unknown, zustand: unknown, klang: unknown, farben: number[][], zeit: number, dt: number): void;
  frei(): void;
}
interface Aktiv { salve: Salve; tafel: number }
interface Zustand { punkte: unknown; dichte: number; wackel: number[]; rauch: number; aktiv: (Aktiv & { alter: number; x: number; y: number; kraft: number })[] }
export interface Show { ton(an: boolean): void; beenden(): void }

const F = 1.5, H = -.6, AUGE = 2;                            // wie im Shader
const PIXEL_START = 2.8e6, MS_VIEL = 14, MS_WENIG = 8.5, MASS_MIN = .4, DICHTE_MIN = .35;
const STILL = { bass: 0, mitte: 0, hoehe: 0, energie: 0, schlag: 0, phase: 0, takt: 0, uhr: 0, traege: 0, verlauf: new Uint8Array(BAENDER * VERLAUF), wellen: new Uint8Array(WELLE * VERLAUF) };
const FARBEN = [[1, 1, 1], [1, 1, 1], [1, 1, 1], [1, 1, 1]];

/** Punkte, die eine Schrift gleichmäßig füllen, in Welteinheiten um die Mitte; breite Texte brechen auf zwei Zeilen um */
function schriftpunkte(text: string, schrift: string, breite: number, hoehe: number): Float32Array {
  const c = document.createElement("canvas"), s = c.getContext("2d", { willReadFrequently: true })!, G = 160;
  const worte = text.split(" "); let zeilen = [text];
  if (text.length > 9 && worte.length > 1) {
    let best = Infinity;
    for (let i = 1; i < worte.length; i++) { const z = [worte.slice(0, i).join(" "), worte.slice(i).join(" ")], l = Math.max(...z.map((x) => x.length)); if (l < best) { best = l; zeilen = z; } }
  }
  s.font = `800 ${G}px ${schrift}`;
  c.width = Math.ceil(Math.max(...zeilen.map((z) => s.measureText(z).width))) + 24; c.height = Math.ceil(zeilen.length * G * 1.1) + 24;
  s.font = `800 ${G}px ${schrift}`; s.textAlign = "center"; s.textBaseline = "middle"; s.fillStyle = "#fff";
  zeilen.forEach((z, i) => s.fillText(z, c.width / 2, 12 + (i + .5) * G * 1.1));
  const b = s.getImageData(0, 0, c.width, c.height).data, voll: number[] = [];
  for (let i = 3, n = 0; i < b.length; i += 4, n++) if (b[i] > 128) voll.push(n);
  const m = Math.min(breite / c.width, hoehe / c.height), aus = new Float32Array(PUNKTE * 2);
  if (!voll.length) return aus;
  // mit dem Goldenen Schnitt über die gefüllten Bildpunkte: gleichmäßig und bei jeder Anzahl vollständig
  for (let i = 0; i < PUNKTE; i++) { const n = voll[Math.floor(((i * .61803398875) % 1) * voll.length)]; aus[i * 2] = ((n % c.width) + Math.random() - c.width / 2) * m; aus[i * 2 + 1] = (c.height / 2 - Math.floor(n / c.width) - Math.random()) * m; }
  return aus;
}

/** null, wenn der Browser keine passende Grafikkarte bietet */
export async function showStarten(leinwand: HTMLCanvasElement, rahmen: Showrahmen): Promise<Show | null> {
  const kern = await Kern.neu(leinwand);
  if (!kern) return null;
  const k = kern as unknown as Lichtkern;
  let ende = false, bild = 0, knall: Knall | null = null;
  k.g.lost.then(() => { if (!ende) rahmen.beiVerlust(); });
  const z = await feuerwerk.bauen(k) as unknown as Zustand, sekunden = () => Math.max(SHOW_S, rahmen.dauer() / 1000);
  let dauer = sekunden(), plan = drehbuch(rahmen.text, dauer), naechste = 0;                // naechste: erste noch nicht gezündete Salve
  let aktiv: Aktiv[] = [], tafel = 0, zuletzt = performance.now(), zeit = 0, stand = -rahmen.rest() / 1000 - 4, ruck = 0, wartet = 0, bildzeit = 1 / 60, gelesen: Salve[] | null = null;

  function flaeche() { const d = Math.min(devicePixelRatio || 1, 2); return [(leinwand.clientWidth || innerWidth) * d, (leinwand.clientHeight || innerHeight) * d] as const; }
  const [b0, h0] = flaeche();
  k.massstab = Math.max(MASS_MIN, Math.min(1, Math.sqrt(PIXEL_START / (b0 * h0))));

  function zuenden(s: Salve, laut: boolean) {
    if (aktiv.length >= PLAETZE) aktiv.splice(aktiv.findIndex((a) => a.salve.art !== "schrift"), 1);
    if (s.art === "schrift") {
      const halb = s.z / F * Math.min(k.W / k.H, 2), punkte = schriftpunkte(s.text ?? "", rahmen.schrift, halb * 1.55, s.z / F * (s.hoehe ?? (s.dauer < 3 ? 1.05 : .72)));
      tafel = (tafel + 1) % TAFELN; k.g.queue.writeBuffer(z.punkte, tafel * PUNKTE * 8, punkte);
    }
    aktiv.push({ salve: s, tafel });
    if (!laut) return;
    ruck = Math.min(1.3, ruck + s.ruck);
    if (!knall || !s.knall) return;
    if (s.art === "rakete") knall.aufstieg(s.x, s.knall, s.dauer);
    else if (s.art === "heuler") knall.heulen(s.x, s.knall, s.kraft);
    else knall.schlag(s.x, s.knall, s.z, s.art === "knaller" && s.knall < 1 ? "kurz" : undefined);
    if (s.art === "blinker" || s.art === "weide") knall.knistern(s.x, s.knall, 2.4);
  }

  function nachregeln(dt: number) {
    bildzeit += (dt - bildzeit) * .05; wartet += dt;
    if (wartet < .5) return;
    wartet = 0;
    const ms = k.gpuMs, viel = ms ? ms > MS_VIEL : bildzeit > 1 / 42;
    if (viel) { k.massstab = Math.max(MASS_MIN, k.massstab * .88); z.dichte = Math.max(DICHTE_MIN, z.dichte * .9); }
    else if (ms && ms < MS_WENIG) { k.massstab = Math.min(1, k.massstab * 1.06); z.dichte = Math.min(1, z.dichte * 1.06); }
  }

  function schritt(jetzt: number) {
    if (ende) return;
    bild = requestAnimationFrame(schritt);
    const dt = Math.min(.1, (jetzt - zuletzt) / 1000), t = -rahmen.rest() / 1000;
    zuletzt = jetzt; zeit += dt;
    nachregeln(dt); k.groesse(...flaeche());
    // Salven, deren Zündung seit dem letzten Bild lag; nach einer Pause (Tab verdeckt) ohne Knall
    const neueDauer = sekunden(), springt = t < stand || t - stand > 6;
    if (springt) { aktiv = []; stand = t - 4; }
    if (neueDauer !== dauer) plan = drehbuch(rahmen.text, dauer = neueDauer);
    if (springt || plan !== gelesen) { gelesen = plan; naechste = plan.findIndex((s) => s.zeit > stand); if (naechste < 0) naechste = plan.length; }
    const laut = t - stand < .5;
    for (; naechste < plan.length && plan[naechste].zeit <= t; naechste++) zuenden(plan[naechste], laut);
    if (stand < -VORSPIEL_S) for (const s of ruhig(stand, Math.min(t, -VORSPIEL_S))) zuenden(s, laut);
    stand = t;
    aktiv = aktiv.filter(({ salve: s }) => t - s.zeit < s.dauer);
    const seite = k.W / k.H, eng = Math.min(1, .5 + seite * .32);
    z.aktiv = aktiv.map(({ salve: s, tafel: nr }) => ({
      salve: s, tafel: nr, alter: t - s.zeit, x: s.x * seite * s.z / F, kraft: s.art === "rakete" || s.art === "heuler" ? s.kraft : s.art === "wasserfall" ? seite * s.z / F : s.kraft * eng,
      y: s.art === "faecher" ? .5 : AUGE + (-.36 + s.y * 1.24 - H) * s.z / F,
    }));
    ruck *= Math.exp(-dt * 5);
    z.wackel = [Math.sin(zeit * 61) * ruck * .011, Math.sin(zeit * 47 + 1) * ruck * .014];
    z.rauch = Math.min(2, .5 + aktiv.length * .05);
    k.blende = t > dauer - 1.5 ? Math.max(0, (dauer - t) / 1.5) : Math.min(1, zeit * 1.6);
    k.blitz = t > 0 && t < .6 ? [1, .95, .85, .55 * Math.exp(-t * 9)] : [0, 0, 0, 0];
    k.bild(feuerwerk, z, STILL, FARBEN, zeit, dt);
  }
  bild = requestAnimationFrame(schritt);

  return {
    ton(an) {
      if (an && !knall) { try { knall = new Knall(); } catch { return; } }
      knall?.wecken(); knall?.laut(an ? .8 : 0);
    },
    beenden() { ende = true; cancelAnimationFrame(bild); knall?.schliessen(); k.frei(); },
  };
}
