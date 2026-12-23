// Das Gehör des Partymodus (RAD-182): Bänder, Hüllkurven und Anschläge aus dem Abgriff der Musik; den Takt findet der
// Taktgeber (taktgeber.ts).
// Leiste, Regie und beide Bühnen hören hierüber, es gibt nur eine Schlagerkennung.
import type { Klangquelle } from "./klangabgriff";
import { Taktgeber } from "./taktgeber";

const BALKEN = 48;
const TEMPO_SONST = 110;                  // läuft, bis der Takt erkannt ist

export class Ohr {
  bass = 0; mitte = 0; hoehe = 0; energie = 0;
  spektrum = new Float32Array(BALKEN);
  /** Leuchten auf den Schlag: springt hoch und klingt ab, 0 bis 1 */
  pulse = 0;
  /** erkanntes Tempo in Schlägen je Minute, 0 = noch unbekannt */
  bpm = 0;
  /** Stelle im Schlag (0 bis 1) und Schläge seit Titelbeginn */
  phase = 0; zaehler = 0;
  /** davon Schläge, bei denen der Takt sicher erkannt war */
  sicher = 0;
  /** der letzte Schlag kam aus der freien Uhr, nicht aus der Musik */
  frei = true;

  /* Mechanik: Werte für alles, was sich bewegt (Scheinwerfer schwenken, Fächer öffnen, Strahl zoomen). Ein Motor folgt
     der Musik nur träge: die Taktuhr läuft stetig mit dem geglätteten Tempo und springt nie mit einem Schlag, Bass und
     Mitte folgen in Sekundenbruchteilen statt im Bildtakt. Licht und Farbe dürfen weiter auf jeden Schlag reagieren */
  lauf = 0; tempoGlatt = TEMPO_SONST; bassRuhig = 0; mitteRuhig = 0;

  private spitzen = [1e-3, 1e-3, 1e-3];
  private takt = new Taktgeber();
  private vorher = new Float32Array(BALKEN);
  /** Anschlag dieses Bildes, der stärkste im letzten Augenblick und der letzten Sekunden */
  private anschlag = 0;
  private anschlagNah = 0;
  private anschlagSpitze = 1e-3;

  constructor(private quelle: Klangquelle) {}

  /** neuer Titel: das Tempo beginnt von vorn */
  neuerTitel(): void { this.takt.vergessen(); this.bpm = 0; this.zaehler = this.sicher = 0; }

  private band(daten: Uint8Array, hz: number, von: number, bis: number): number {
    const a = Math.max(1, Math.floor(von / hz)), b = Math.min(daten.length - 1, Math.ceil(bis / hz));
    let s = 0;
    for (let i = a; i <= b; i++) s += daten[i] * daten[i];
    return Math.sqrt(s / (b - a + 1)) / 255;
  }

  /** Werte werden an ihrer eigenen jüngsten Spitze gemessen: leise wie laute Musik füllen den Bereich */
  private norm(i: number, v: number): number {
    this.spitzen[i] = Math.max(v, this.spitzen[i] * .9975, .04);
    return Math.min(1, v / this.spitzen[i]);
  }

  schritt(dt: number): void {
    let roh = [0, 0, 0];
    const { ctx, analysator, daten, laeuft } = this.quelle;
    const hoert = !!(ctx && analysator && daten && laeuft);
    if (hoert) {
      this.quelle.lesen();
      const hz = ctx.sampleRate / analysator.fftSize;
      roh = [this.band(daten, hz, 35, 140), this.band(daten, hz, 140, 2000), this.band(daten, hz, 2000, 11000)];
      let anschlag = 0;
      for (let i = 0; i < BALKEN; i++) {
        const f0 = 40 * Math.pow(400, i / BALKEN), f1 = 40 * Math.pow(400, (i + 1) / BALKEN);
        let m = 0;
        for (let j = Math.floor(f0 / hz); j <= Math.ceil(f1 / hz); j++) m = Math.max(m, daten[j] || 0);
        m /= 255;
        anschlag += Math.max(0, m - this.vorher[i]) * (i < 12 ? 2 : 1);       // tiefe Töne tragen den Takt
        this.vorher[i] = m;
        this.spektrum[i] += (m - this.spektrum[i]) * (m > this.spektrum[i] ? .6 : .12);
      }
      this.anschlag = anschlag / BALKEN;
      this.anschlagNah = Math.max(this.anschlag, this.anschlagNah * Math.exp(-dt * 9));
      this.anschlagSpitze = Math.max(this.anschlag, this.anschlagSpitze * Math.exp(-dt * .3), 1e-3);
    } else for (let i = 0; i < BALKEN; i++) this.spektrum[i] *= .9;
    const n = roh.map((v, i) => this.norm(i, v));
    const glatt = (alt: number, neu: number, auf: number, ab: number) => alt + (neu - alt) * (neu > alt ? auf : ab);
    this.bass = glatt(this.bass, n[0], .55, .14);
    this.mitte = glatt(this.mitte, n[1], .4, .08);
    this.hoehe = glatt(this.hoehe, n[2], .6, .2);
    this.energie = glatt(this.energie, (roh[0] + roh[1]) * 2, .02, .01);
    this.zaehlen(hoert, dt);

    const traege = (alt: number, neu: number, sekunden: number) => alt + (neu - alt) * Math.min(1, dt / sekunden);
    this.tempoGlatt = traege(this.tempoGlatt, this.bpm || TEMPO_SONST, 3);
    this.lauf += dt * this.tempoGlatt / 60;
    this.bassRuhig = traege(this.bassRuhig, this.bass, .9);
    this.mitteRuhig = traege(this.mitteRuhig, this.mitte, 1.2);
  }

  /** Schläge zählen; solange der Takt nicht erkannt ist, läuft die Uhr frei und sanfter weiter */
  private zaehlen(hoert: boolean, dt: number): void {
    this.pulse *= Math.exp(-dt * 7);
    const schlag = this.takt.schritt(hoert ? this.anschlag : null, dt, TEMPO_SONST);
    this.bpm = this.takt.bpm;
    this.phase = this.takt.phase;
    if (!schlag) return;
    this.zaehler++;
    this.frei = !hoert || !this.takt.erkannt;
    if (!this.frei) this.sicher++;
    this.pulse = this.frei ? Math.max(this.pulse, .25) : .6 + .4 * Math.min(1, this.anschlagNah / this.anschlagSpitze);
  }
}
