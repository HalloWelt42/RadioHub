// Klang der Silvestershow (RAD-198) aus echten Aufnahmen (klang/, Herkunft in QUELLEN.md): Knalle, je nach Größe kurz und
// hart, tief oder lang rollend, Heuler und Raketenstarts; nur das Knistern erzeugt das Gerät. Mischt sich zum laufenden Ton, ohne ihn anzufassen;
// ein Begrenzer hält viele Schläge zugleich im Rahmen.

const ADRESSEN = import.meta.glob<string>("./klang/*.mp3", { eager: true, query: "?url", import: "default" });
type Schlag = "kurz" | "tief" | "rollend" | "gross";
type Klang = Schlag | "heuler" | "start";
/** gleichzeitige Klänge; darüber fallen die leisen weg */
const STIMMEN_MAX = 26;
/** Steigen gegen Knall, wie in den Mitschnitten: der Schlag bleibt klar lauter */
const STEIGEN = .42;

export class Knall {
  private readonly klaenge: Record<Klang, AudioBuffer[]> = { kurz: [], tief: [], rollend: [], gross: [], heuler: [], start: [] };
  private stimmen = 0;
  private readonly ton: AudioContext;
  private readonly aus: GainNode;
  private readonly hall: ConvolverNode;
  private readonly rauschen: AudioBuffer;

  constructor() {
    const c = this.ton = new AudioContext(), bis = c.createDynamicsCompressor();
    bis.threshold.value = -14; bis.ratio.value = 9; bis.attack.value = .002; bis.release.value = .25;
    this.aus = c.createGain(); this.aus.connect(bis); bis.connect(c.destination);
    this.rauschen = this.puffer(2, () => 1);
    this.hall = c.createConvolver(); this.hall.buffer = this.puffer(2.6, (x) => (1 - x) ** 3.2 * (x < .02 ? 0 : 1));
    for (const [pfad, adresse] of Object.entries(ADRESSEN)) {
      const klang = /(kurz|tief|rollend|gross|heuler|start)/.exec(pfad)![1] as Klang;
      void fetch(adresse).then((a) => a.arrayBuffer()).then((b) => c.decodeAudioData(b)).then((b) => { this.klaenge[klang].push(b); }).catch(() => undefined);
    }
    const h = c.createGain(); h.gain.value = .3; this.hall.connect(h); h.connect(this.aus);
  }

  private puffer(s: number, huelle: (x: number) => number): AudioBuffer {
    const n = Math.round(s * this.ton.sampleRate), b = this.ton.createBuffer(2, n, this.ton.sampleRate);
    for (let k = 0; k < 2; k++) { const d = b.getChannelData(k); for (let i = 0; i < n; i++) d[i] = (Math.random() * 2 - 1) * huelle(i / n); }
    return b;
  }

  /** 0 stumm bis 1 */
  laut(wert: number): void { this.aus.gain.setTargetAtTime(wert, this.ton.currentTime, .05); }

  /** ohne Bedienung lässt der Browser keinen Ton zu; dann bleibt es still */
  wecken(): void { if (this.ton.state === "suspended") void this.ton.resume().catch(() => undefined); }

  private stimme(x: number, ab: number): GainNode {
    const g = this.ton.createGain(), p = this.ton.createStereoPanner(); p.pan.value = Math.max(-.8, Math.min(.8, x * .8));
    g.gain.setValueAtTime(0, ab); g.connect(p); p.connect(this.aus); p.connect(this.hall); return g;
  }

  private rauschstoss(x: number, ab: number, art: BiquadFilterType, hz: number, bisHz: number, laut: number, dauer: number): void {
    const q = this.ton.createBufferSource(), f = this.ton.createBiquadFilter(), g = this.stimme(x, ab);
    q.buffer = this.rauschen; f.type = art; f.frequency.setValueAtTime(hz, ab); f.frequency.exponentialRampToValueAtTime(bisHz, ab + dauer);
    g.gain.linearRampToValueAtTime(laut, ab + .004); g.gain.exponentialRampToValueAtTime(.0004, ab + dauer);
    q.connect(f); f.connect(g); q.start(ab, Math.random() * 1.2, dauer + .05);
  }

  private sorte(staerke: number): Schlag {
    if (staerke >= 1.5) return "gross";
    if (staerke >= .95) return "rollend";
    const w = Math.random();
    return staerke < .4 ? (w < .75 ? "kurz" : "tief") : w < .45 ? "kurz" : w < .88 ? "tief" : "rollend";
  }

  /** ein Knall; entfernt klingt er später und dumpfer, jeder etwas anders */
  schlag(x: number, staerke: number, z: number, wunsch?: Schlag): void {
    const sorte = wunsch ?? this.sorte(staerke), auswahl = this.klaenge[sorte];
    if (this.ton.state !== "running" || !auswahl.length || (this.stimmen >= STIMMEN_MAX && staerke < 1)) return;
    const ab = this.ton.currentTime + Math.max(0, z - 45) / 340, q = this.ton.createBufferSource(), f = this.ton.createBiquadFilter(), g = this.stimme(x, ab);
    q.buffer = auswahl[Math.floor(Math.random() * auswahl.length)]; q.playbackRate.value = sorte === "gross" ? 1 : .84 + Math.random() * .34;
    f.type = "lowpass"; f.frequency.value = 14000 * Math.exp(-Math.max(0, z - 55) / 28);
    g.gain.setValueAtTime(Math.min(1.25, staerke * .95), ab);
    q.connect(f); f.connect(g); this.stimmen++; q.onended = () => { this.stimmen--; g.disconnect(); }; q.start(ab);
  }

  /** Rakete steigt, pfeifend oder nur zischend; die Aufnahme passt sich der Steigzeit an und endet mit ihr */
  steigen(x: number, laut: number, dauer: number, z: number, pfeift: boolean): void {
    const auswahl = this.klaenge[pfeift ? "heuler" : "start"];
    if (this.ton.state !== "running" || !auswahl.length || this.stimmen >= STIMMEN_MAX) return;
    const ab = this.ton.currentTime, bis = ab + dauer, q = this.ton.createBufferSource(), f = this.ton.createBiquadFilter(), g = this.stimme(x, ab);
    // die kürzeste Dehnung zuerst, damit die Tonhöhe natürlich bleibt; unter den drei besten entscheidet der Zufall
    const passend = [...auswahl].sort((p, r) => Math.abs(Math.log(p.duration / dauer)) - Math.abs(Math.log(r.duration / dauer))).slice(0, 3);
    q.buffer = passend[Math.floor(Math.random() * passend.length)]; q.playbackRate.value = Math.max(.86, Math.min(1.18, q.buffer.duration / dauer)) * (.96 + Math.random() * .08);
    f.type = "lowpass"; f.frequency.value = 15000 * Math.exp(-Math.max(0, z - 50) / 45);
    g.gain.linearRampToValueAtTime(laut * STEIGEN, ab + .03); g.gain.setValueAtTime(laut * STEIGEN, bis - .06); g.gain.linearRampToValueAtTime(0, bis);
    q.connect(f); f.connect(g); this.stimmen++; q.onended = () => { this.stimmen--; g.disconnect(); }; q.start(ab); q.stop(bis + .02);
  }

  knistern(x: number, laut: number, dauer: number): void {
    if (this.ton.state !== "running") return;
    for (let i = 0; i < 46; i++) this.rauschstoss(x + (Math.random() - .5) * .5, this.ton.currentTime + .4 + Math.random() ** .8 * dauer, "highpass", 3000 + Math.random() * 3000, 2500, laut * (.05 + .2 * Math.random()), .018);
  }

  schliessen(): void { this.aus.gain.setTargetAtTime(0, this.ton.currentTime, .06); setTimeout(() => void this.ton.close(), 350); }
}
