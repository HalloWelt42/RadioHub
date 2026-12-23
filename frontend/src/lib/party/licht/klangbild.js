// Klangbild der Lichtbühne (RAD-182): aus den letzten Abtastwerten werden 128 Bänder mit Verlauf, Wellenform und ruhige
// Uhren für die Grafikkarte. Schlag und Tempo kommen vom gemeinsamen Gehör (../ohr.ts).

export const BAENDER = 128, VERLAUF = 256, WELLE = 256;
const N = 2048, LOG = 11, ZEILE = 1 / 60;
const TIEF = 36, HOCH = 14000;
const KOS = new Float32Array(N / 2), SIN = new Float32Array(N / 2), FENSTER = new Float32Array(N), UMKEHR = new Uint16Array(N);
for (let i = 0; i < N / 2; i++) { KOS[i] = Math.cos(2 * Math.PI * i / N); SIN[i] = Math.sin(2 * Math.PI * i / N); }
for (let i = 0; i < N; i++) {
  FENSTER[i] = .5 - .5 * Math.cos(2 * Math.PI * i / (N - 1));
  let r = 0; for (let b = 0; b < LOG; b++) if (i & (1 << b)) r |= 1 << (LOG - 1 - b); UMKEHR[i] = r;
}
const re = new Float32Array(N), im = new Float32Array(N);

function fft() {
  for (let n = 2; n <= N; n <<= 1) {
    const h = n >> 1, s = N / n;
    for (let i = 0; i < N; i += n) for (let j = 0; j < h; j++) {
      const c = KOS[j * s], d = -SIN[j * s], a = i + j, b = a + h;
      const x = re[b] * c - im[b] * d, y = re[b] * d + im[b] * c;
      re[b] = re[a] - x; im[b] = im[a] - y; re[a] += x; im[a] += y;
    }
  }
}

export class Klangbild {
  verlauf = new Uint8Array(BAENDER * VERLAUF);              // Zeile 0 ist jetzt, je Zeile 1/60 s
  wellen = new Uint8Array(WELLE * VERLAUF).fill(128);
  band = new Float32Array(BAENDER);
  eigen = new Float32Array(BAENDER).fill(.05);
  proben = new Float32Array(N);
  zeile = new Uint8Array(WELLE);
  bass = 0; mitte = 0; hoehe = 0; energie = 0; traege = 0; schlag = 0;
  takt = 0; phase = 0; uhr = 0;
  spitze = .2; rest = 0; zug = 0; gezaehlt = 0;

  /** eine Auswertung je Bild
   * @param {import("../klangabgriff").Klangquelle} quelle
   * @param {import("../ohr").Ohr} ohr
   * @param {number} dt */
  schritt(quelle, ohr, dt) {
    if (quelle.laeuft && quelle.ctx) quelle.probenLesen(this.proben); else this.proben.fill(0);
    this.zerlegen((quelle.ctx?.sampleRate ?? 48000) / N, dt);
    this.huellen(dt);
    this.uhren(ohr, dt);
    this.fortschreiben(dt);
  }

  zerlegen(hz, dt) {
    const p = this.proben;
    for (let i = 0; i < N; i++) { re[UMKEHR[i]] = p[i] * FENSTER[i]; im[UMKEHR[i]] = 0; }
    for (let i = 0; i < WELLE; i++) this.zeile[i] = 128 + 127 * Math.max(-1, Math.min(1, p[N - WELLE * 4 + i * 4] * 1.4));
    fft();
    const auf = 1 - Math.exp(-dt * 38), ab = 1 - Math.exp(-dt * 7);
    let gipfel = 0;
    for (let b = 0; b < BAENDER; b++) {
      const f0 = TIEF * Math.pow(HOCH / TIEF, b / BAENDER) / hz, f1 = TIEF * Math.pow(HOCH / TIEF, (b + 1) / BAENDER) / hz;
      let m = 0;
      if (f1 - f0 < 1.5) { const k = Math.floor(f0), t = f0 - k; m = Math.hypot(re[k], im[k]) * (1 - t) + Math.hypot(re[k + 1], im[k + 1]) * t; }
      else for (let k = Math.floor(f0); k < f1; k++) m = Math.max(m, Math.hypot(re[k], im[k]));
      const v = m / N * 4 * Math.pow(1 + b / 18, .85);      // Höhen anheben, sie sind von Natur aus leiser
      gipfel = Math.max(gipfel, v);
      // Aussteuerung je Band: teils am ganzen Klang, teils am eigenen Höchstwert, so arbeiten auch leise Bänder
      const e = this.eigen[b]; this.eigen[b] = Math.max(.004, v > e ? e + (v - e) * .3 : e * Math.exp(-dt * .15));
      const ziel = Math.pow(Math.min(1, v / (Math.pow(this.spitze, .4) * Math.pow(this.eigen[b], .6))), .9);
      this.band[b] += (ziel - this.band[b]) * (ziel > this.band[b] ? auf : ab);
    }
    this.spitze = Math.max(.02, gipfel > this.spitze ? this.spitze + (gipfel - this.spitze) * .25 : this.spitze * Math.exp(-dt * .12));
  }

  mittel(a, b) { let s = 0; for (let i = a; i < b; i++) s += this.band[i]; return s / (b - a); }

  huellen(dt) {
    const tief = this.mittel(2, 26), folgen = (alt, neu, tempo) => alt + (neu - alt) * (1 - Math.exp(-dt * tempo));
    this.bass = folgen(this.bass, tief, tief > this.bass ? 38 : 6);
    this.mitte = folgen(this.mitte, this.mittel(34, 82), 10);
    this.hoehe = folgen(this.hoehe, this.mittel(86, 124), 14);
    this.energie = folgen(this.energie, this.mittel(0, 124), 1.6);
    this.traege = folgen(this.traege, tief, 2.2);
  }

  /* Der Takt läuft stetig und wird vom Schlag nur sanft gezogen, nie gesetzt: so ruckt nichts, was sich bewegt */
  uhren(ohr, dt) {
    this.schlag *= Math.exp(-dt * 5.2);
    if (ohr.zaehler !== this.gezaehlt) {
      this.gezaehlt = ohr.zaehler;
      if (!ohr.frei) { this.schlag = 1; this.zug = (Math.round(this.takt) - this.takt) * .35; }
    }
    const z = this.zug * (1 - Math.exp(-dt * 4)); this.zug -= z;
    this.takt += Math.max(0, dt * ohr.tempoGlatt / 60 + z); this.phase = this.takt % 1;
    this.uhr += dt * (.35 + 1.1 * this.energie + .5 * this.traege);
  }

  fortschreiben(dt) {
    this.rest += dt;
    while (this.rest >= ZEILE - 1e-6) {
      this.rest -= ZEILE;
      this.verlauf.copyWithin(BAENDER, 0, BAENDER * (VERLAUF - 1)); this.wellen.copyWithin(WELLE, 0, WELLE * (VERLAUF - 1));
      for (let b = 0; b < BAENDER; b++) this.verlauf[b] = 255 * Math.min(1, this.band[b]);
      this.wellen.set(this.zeile);
    }
  }
}
