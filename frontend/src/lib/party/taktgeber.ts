// Taktgeber des Partymodus (RAD-182): findet Tempo und Schlag aus der Stärke der Anschläge.
// Statt auf einzelne laute Bässe zu warten (bei durchgehendem Bass gibt es keine), wird gemessen, in welchem Abstand
// sich die Anschläge der letzten Sekunden wiederholen (Autokorrelation). Eine Uhr in diesem Tempo wird sanft auf die
// Lage der Anschläge gezogen; sie springt nie.

const RASTER = 100;                       // Messpunkte je Sekunde
const LAENGE = 10 * RASTER;               // so weit schaut die Messung zurück
const MINDESTENS = 3 * RASTER;            // ab hier wird gemessen
const PRUEFABSTAND = .25;                 // Sekunden zwischen zwei Messungen
const TIEF = 66, HOCH = 182, SCHRITT = .5;
const ERWARTET = 116, STREUUNG = .8;      // Hörgewohnheit: im Zweifel eher mittleres Tempo als das halbe oder doppelte
const SICHER = .12;                       // ab dieser Ähnlichkeit gilt der Takt als erkannt
const GLEICH = .04;                       // so nah liegt dasselbe Tempo
const BEHARRUNG = 1.25;                   // so viel deutlicher muss ein anderes Tempo sein
/** Zeugen eines Tempos, je mit Gewicht: der nächste Schlag, der übernächste, der nächste Takt (vier Schläge) und der
    halbe Schlag. Zwei Drittel sprechen dagegen: dort liegt der Schlag eines anderthalbmal so schnellen Tempos */
const ZEUGEN = [[1, 1.6], [2, .6], [4, 1], [1 / 2, .7], [2 / 3, -.9]] as const;

const nah = (a: number, b: number): boolean => Math.abs(a - b) < b * GLEICH;

export class Taktgeber {
  /** erkanntes Tempo in Schlägen je Minute, 0 = noch unbekannt */
  bpm = 0;
  /** Stelle im Schlag, 0 bis 1 */
  phase = 0;
  /** 0 bis 1: wie deutlich sich die Anschläge im Takt wiederholen */
  sicherheit = 0;

  private huelle = new Float32Array(LAENGE);
  private gefuellt = 0;
  private stelle = 0;
  private rest = 0;
  private wartet = 0;
  private zug = 0;
  private anwaerter = 0;
  private bestaetigt = 0;
  /** das laufende Tempo trug bei der letzten Messung nicht: ein besseres gilt sofort */
  private unsicher = false;

  vergessen(): void {
    this.gefuellt = this.wartet = this.zug = this.anwaerter = this.bestaetigt = 0;
    this.bpm = this.sicherheit = 0;
  }

  get erkannt(): boolean { return this.bpm > 0 && this.sicherheit >= SICHER; }

  /** eine Anschlagstärke je Bild; wahr, wenn in diesem Bild ein Schlag beginnt */
  schritt(anschlag: number | null, dt: number, tempoSonst: number): boolean {
    if (anschlag !== null) this.merken(anschlag, dt);
    const z = this.zug * (1 - Math.exp(-dt * 6));
    this.zug -= z;
    this.phase += Math.max(0, dt * (this.bpm || tempoSonst) / 60 + z);
    if (this.phase < 1) return false;
    this.phase %= 1;
    return true;
  }

  private merken(anschlag: number, dt: number): void {
    this.rest += dt * RASTER;
    for (; this.rest >= 1; this.rest--) {
      this.huelle[this.stelle] = anschlag;
      this.stelle = (this.stelle + 1) % LAENGE;
      this.gefuellt = Math.min(LAENGE, this.gefuellt + 1);
    }
    this.wartet += dt;
    if (this.wartet < PRUEFABSTAND || this.gefuellt < MINDESTENS) return;
    this.wartet = 0;
    this.messen();
  }

  private messen(): void {
    const n = this.gefuellt, h = new Float32Array(n);
    let mittel = 0;
    for (let i = 0; i < n; i++) mittel += h[i] = this.huelle[(this.stelle - n + i + LAENGE) % LAENGE];
    mittel /= n;
    for (let i = 0; i < n; i++) h[i] -= mittel;
    const weit = Math.min(n - RASTER, Math.ceil(60 / TIEF * RASTER * 4) + 2), aehnlich = new Float32Array(weit);
    for (let l = 0; l < weit; l++) { let s = 0; for (let i = l; i < n; i++) s += h[i] * h[i - l]; aehnlich[l] = s / (n - l); }
    if (aehnlich[0] < 1e-9) { this.sicherheit = 0; return; }
    const bei = (l: number) => { const k = Math.floor(l), t = l - k; return k + 1 < weit ? aehnlich[k] * (1 - t) + aehnlich[k + 1] * t : 0; };
    const wertVon = (b: number) => {
      const l = 60 / b * RASTER, gewohnt = Math.exp(-.5 * (Math.log2(b / ERWARTET) / STREUUNG) ** 2);
      return ZEUGEN.reduce((s, [schlaege, gewicht]) => s + gewicht * bei(l * schlaege), 0) * gewohnt;
    };
    this.unsicher = this.bpm > 0 && bei(60 / this.bpm * RASTER) < aehnlich[0] * SICHER;
    let best = 0, tempo = 0;
    for (let b = TIEF; b <= HOCH; b += SCHRITT) { const wert = wertVon(b); if (wert > best) { best = wert; tempo = b; } }
    if (this.erkannt && !nah(tempo, this.bpm) && best < wertVon(this.bpm) * BEHARRUNG) tempo = this.bpm;
    this.sicherheit = tempo ? Math.max(0, Math.min(1, bei(60 / tempo * RASTER) / aehnlich[0])) : 0;
    if (this.sicherheit < SICHER) return;
    this.uebernehmen(tempo);
    this.ausrichten(h);
  }

  /** nah am alten Tempo: nachführen; ein anderes gilt erst, wenn es sich dreimal bestätigt */
  private uebernehmen(tempo: number): void {
    if (!this.bpm || (this.unsicher && !nah(tempo, this.bpm))) this.bpm = tempo;
    else if (nah(tempo, this.bpm)) { this.bpm += (tempo - this.bpm) * .2; this.bestaetigt = 0; }
    else {
      this.bestaetigt = nah(tempo, this.anwaerter) ? this.bestaetigt + 1 : 1;
      this.anwaerter = tempo;
      if (this.bestaetigt >= 3) { this.bpm = tempo; this.bestaetigt = 0; }
    }
  }

  /** Lage der Schläge: die Verschiebung, bei der ein Kamm im Tempo die meisten Anschläge trifft */
  private ausrichten(h: Float32Array): void {
    const l = 60 / this.bpm * RASTER, zinken = Math.min(8, Math.floor(h.length / l) - 1);
    let best = -Infinity, versatz = 0;
    for (let p = 0; p < l; p++) {
      let s = 0;
      for (let k = 0; k < zinken; k++) { const i = Math.round(h.length - 1 - p - k * l); s += h[i] + .5 * ((h[i - 1] ?? 0) + (h[i + 1] ?? 0)); }
      if (s > best) { best = s; versatz = p; }
    }
    const fehlt = versatz / l - this.phase;
    this.zug = (fehlt - Math.round(fehlt)) * .5;
  }
}
