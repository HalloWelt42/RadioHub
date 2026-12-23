// Die Regie des Partymodus (RAD-182): welcher Effekt läuft, in welchen Farben, wann gewechselt und geblitzt wird.
// Sie kennt weder Leiste noch Zeichner; beide Bühnen (licht/, flach/) malen, was hier steht.
import { Ohr } from "./ohr";
import type { Klangquelle } from "./klangabgriff";
import { EFFEKTE, GRUPPEN, PALETTEN, STAERKE, type Rgb } from "./verzeichnis";
import type { PartyWahl } from "./wahl";

const REIHE = [...GRUPPEN.chill, ...GRUPPEN.effekt];
/* Modus aus dem Takt: nach 16 erkannten Schlägen eines Titels entscheidet das Tempo, schnelle Titel bekommen den Effekt-Modus,
   ruhige den Chill-Modus. Die Wahl gilt bis zum nächsten Titel; eine Hand an der Gruppentaste geht vor */
const TAKT_GRENZE = 110, TAKT_SCHLAEGE = 16, AUTOMATIK_SCHLAEGE = 32;
const COVER_KANTE = 1024;

const rgb = (hex: string): Rgb => { const n = parseInt(hex.slice(1), 16); return [n >> 16 & 255, n >> 8 & 255, n & 255]; };
const mische = (a: Rgb, b: Rgb, k: number): Rgb => [a[0] + (b[0] - a[0]) * k, a[1] + (b[1] - a[1]) * k, a[2] + (b[2] - a[2]) * k];

export class Regie {
  readonly ohr: Ohr;
  /** Cover des laufenden Titels als Bildfläche; coverStand zählt mit jedem neuen Bild hoch */
  readonly cover = document.createElement("canvas");
  coverStand = 0;
  /** Deckung des Blitzes in der ersten Farbe, 0 = keiner */
  blitz = 0;

  private taktEntschieden = false;
  private autoZuletzt = -1;
  private coverFarben: Rgb[] = [];
  private blitzZuletzt = 0;
  private blitzZaehler = -1;

  constructor(quelle: Klangquelle, readonly wahl: PartyWahl, private melden: () => void) {
    this.ohr = new Ohr(quelle);
    this.cover.width = this.cover.height = COVER_KANTE;
    this.coverSetzen(null);
  }

  /** ein Bild weiter: hören, dann wechseln und blitzen, wenn es an der Zeit ist */
  schritt(t: number, dt: number): void {
    this.ohr.schritt(dt);
    this.automatik();
    this.modusAusTakt();
    this.blitzen(t, dt);
  }

  get staerke(): number { return STAERKE[this.wahl.staerke].k; }

  farben(): Rgb[] { const p = PALETTEN[this.wahl.palette]; return p.farben ? p.farben.map(rgb) : this.coverFarben; }

  /** Farbe Nummer i wechselt alle acht Schläge weich zur nächsten der Palette */
  farbe(i: number): Rgb {
    const f = this.farben(), { zaehler, phase } = this.ohr;
    const schritt = Math.floor(zaehler / 8), k = Math.min(1, ((zaehler % 8) + phase) / 1.5);
    return mische(f[(i + schritt - 1 + f.length * 9) % f.length], f[(i + schritt) % f.length], k);
  }

  effektWaehlen(i: number): void {
    const w = this.wahl;
    if (i === w.effekt || !EFFEKTE[i]) return;
    const { gruppe } = EFFEKTE[i];
    w.effekt = i; w.gruppe = gruppe; w.zuletzt[gruppe] = i;
    this.melden();
  }
  effektSchritt(d: number): void { this.effektWaehlen(REIHE[(REIHE.indexOf(this.wahl.effekt) + d + REIHE.length) % REIHE.length]); }
  gruppeWechseln(vonHand = false): void {
    if (vonHand) this.taktEntschieden = true;
    this.effektWaehlen(this.wahl.zuletzt[this.wahl.gruppe === "effekt" ? "chill" : "effekt"]);
  }
  /** das Tempo soll den Modus neu entscheiden */
  taktNeuEntscheiden(): void { this.taktEntschieden = false; }
  neuerTitel(): void { this.taktEntschieden = false; this.ohr.neuerTitel(); }

  private automatik(): void {
    const { zaehler } = this.ohr;
    if (!this.wahl.automatik || zaehler === 0 || zaehler % AUTOMATIK_SCHLAEGE !== 0 || this.autoZuletzt === zaehler) return;
    const liste = GRUPPEN[this.wahl.gruppe];
    this.autoZuletzt = zaehler;
    this.effektWaehlen(liste[(liste.indexOf(this.wahl.effekt) + 1) % liste.length]);
  }

  private modusAusTakt(): void {
    if (!this.wahl.taktwahl || this.taktEntschieden || this.ohr.sicher < TAKT_SCHLAEGE) return;
    this.taktEntschieden = true;
    if ((this.ohr.bpm >= TAKT_GRENZE ? "effekt" : "chill") !== this.wahl.gruppe) this.gruppeWechseln();
  }

  /** Blitz: nur auf starke erkannte Schläge, höchstens drei je Sekunde, in Farbe statt grellem Weiß */
  private blitzen(t: number, dt: number): void {
    const { frei, zaehler, pulse } = this.ohr;
    this.blitz = this.blitz > .01 ? this.blitz * Math.exp(-dt * 16) : 0;
    if (!this.wahl.blitz || frei || zaehler === this.blitzZaehler || pulse <= .8 || t - this.blitzZuletzt <= .34) return;
    this.blitzZuletzt = t; this.blitzZaehler = zaehler; this.blitz = .42;
  }

  /** Cover des laufenden Titels und seine Farben; ohne Bild ein ruhiges Muster aus der ersten Farbwelt */
  coverSetzen(bild: HTMLImageElement | null): void {
    const g = this.cover.getContext("2d");
    if (!g) return;
    if (bild) g.drawImage(bild, 0, 0, COVER_KANTE, COVER_KANTE); else this.coverMuster(g);
    this.coverFarben = this.farbenAus(g);
    this.coverStand++;
  }

  private coverMuster(g: CanvasRenderingContext2D): void {
    const n = COVER_KANTE;
    g.fillStyle = "#140a20"; g.fillRect(0, 0, n, n);
    PALETTEN[0].farben!.forEach((farbe, i) => {
      const x = n * [.3, .72, .5, .8][i], y = n * [.28, .38, .75, .8][i], r = g.createRadialGradient(x, y, 0, x, y, n * .5);
      r.addColorStop(0, farbe + "cc"); r.addColorStop(1, farbe + "00"); g.fillStyle = r; g.fillRect(0, 0, n, n);
    });
    g.strokeStyle = "rgba(255,255,255,.16)"; g.lineWidth = n / 256;
    for (let r = n * .1; r < n * .7; r += n * .06) { g.beginPath(); g.arc(n / 2, n / 2, r, 0, Math.PI * 2); g.stroke(); }
  }

  /** je Viertel der Mittelwert, kräftig gesättigt; sperrt ein fremdes Bild das Auslesen, bleibt die erste Farbwelt */
  private farbenAus(g: CanvasRenderingContext2D): Rgb[] {
    const n = COVER_KANTE, h = n / 2;
    try {
      const d = g.getImageData(0, 0, n, n).data;
      return [[0, 0], [1, 0], [0, 1], [1, 1]].map(([vx, vy]) => {
        const s = [0, 0, 0];
        for (let y = vy * h; y < (vy + 1) * h; y += 16) for (let x = vx * h; x < (vx + 1) * h; x += 16) for (let k = 0; k < 3; k++) s[k] += d[(y * n + x) * 4 + k];
        const hell = Math.max(...s) || 1;
        return s.map((v) => Math.pow(v / hell, 1.8) * 255) as Rgb;
      });
    } catch { return PALETTEN[0].farben!.map(rgb); }
  }
}
