// Partymodus (RAD-182): die Bühne zeichnet Licht, Effekte und den Vorspann auf eine Leinwand und hört dabei auf die Musik.
// Übernommen aus Entwurf 02 (00_Private/Entwürfe/RadioHub/RAD-182 Partymodus/02). Die Bühne kennt weder Oberfläche noch
// Player: den Ton liefert ein Abgriff (klangabgriff.ts), Texte und Tasten macht PartyEbene.svelte, die Wahl (zustand)
// gehört dem Aufrufer und wird hier nur gelesen und geändert.

/**
 * @typedef {{ ctx: AudioContext | null, analysator: AnalyserNode | null, daten: Uint8Array | null, laeuft: boolean,
 *   lesen(): void, lautstaerke: number }} Klangquelle
 * @typedef {{ gruppe: "chill" | "effekt", zuletzt: { chill: number, effekt: number }, effekt: number, palette: number,
 *   staerke: number, blitz: boolean, automatik: boolean, taktwahl: boolean }} Wahl
 */

/**
 * @param {HTMLCanvasElement} leinwand
 * @param {Klangquelle} quelle
 * @param {Wahl} wahl
 * @param {{ beiAenderung?: () => void, vorspannZeile?: () => string }} [rueckruf]
 */
export function buehneErzeugen(leinwand, quelle, wahl, rueckruf = {}) {
const melden = () => rueckruf.beiAenderung?.();
const zustand = Object.assign(wahl, { taktEntschieden: false, vorEffekt: -1, ueberblend: 1, farbStand: [], coverFarben: null, autoZuletzt: -1 });

/* ═══════════ Farben ═══════════ */
const PALETTEN = [
  { id: "buehne", farben: ["#ff2bd6", "#00dcff", "#ff9900", "#8f3cff"] },
  { id: "club", farben: ["#0066ff", "#8f3cff", "#00dcff", "#ff2bd6"] },
  { id: "glut", farben: ["#ff1a0d", "#ff9900", "#ff5a00", "#ff2b6a"] },
  { id: "wald", farben: ["#00d23c", "#00dcff", "#7cff00", "#0066ff"] },
  { id: "cover", farben: null },          /* aus dem Cover des laufenden Titels */
];
const rgb = (hex) => { const n = parseInt(hex.slice(1), 16); return [n >> 16 & 255, n >> 8 & 255, n & 255]; };
const rgba = (c, a) => `rgba(${c[0] | 0},${c[1] | 0},${c[2] | 0},${Math.max(0, Math.min(1, a)).toFixed(3)})`;
const mische = (a, b, k) => [a[0] + (b[0] - a[0]) * k, a[1] + (b[1] - a[1]) * k, a[2] + (b[2] - a[2]) * k];

/* ═══════════ Klang: Abgriff der Musik und der Kinoklang zum Vorspann (eigene Knoten, gehen direkt zum Ausgang) ═══════════ */
const klang = {
  get ctx() { return quelle.ctx; }, get analysator() { return quelle.analysator; }, get daten() { return quelle.daten; },
  get laeuft() { return quelle.laeuft; }, lesen() { quelle.lesen(); },
  bus: null, rauschen: null, hallKnoten: null,
  /* Busse und Rauschen einmal je Kontext */
  vorbereiten() {
    if (!this.ctx) return false;
    if (this.bus && this.bus.context === this.ctx) return true;
    this.bus = this.ctx.createGain(); this.bus.connect(this.ctx.destination);
    const n = this.ctx.sampleRate; this.rauschen = this.ctx.createBuffer(1, n, n);
    const d = this.rauschen.getChannelData(0); for (let i = 0; i < n; i++) d[i] = Math.random() * 2 - 1;
    return true;
  },
  vorspann(dauer) {
    if (!this.vorbereiten() || this.ctx.state !== "running") return;
    this.bus.gain.value = .55 * quelle.lautstaerke;
    this.auftaktKlang(this.ctx.currentTime + .03, dauer);
  },
  hall() {
    if (this.hallKnoten && this.hallKnoten.context === this.ctx) return this.hallKnoten;
    const n = Math.floor(this.ctx.sampleRate * 3.4), b = this.ctx.createBuffer(2, n, this.ctx.sampleRate);
    for (let k = 0; k < 2; k++) { const d = b.getChannelData(k); for (let i = 0; i < n; i++) d[i] = (Math.random() * 2 - 1) * Math.pow(1 - i / n, 2.8); }
    const cv = this.ctx.createConvolver(), g = this.ctx.createGain(); cv.buffer = b; g.gain.value = .5; cv.connect(g); g.connect(this.bus);
    return (this.hallKnoten = cv);
  },
  huelle(g, t0, punkte) {
    g.gain.setValueAtTime(.0001, t0);
    for (const [zeit, wert, art] of punkte) art === "exp" ? g.gain.exponentialRampToValueAtTime(Math.max(.0001, wert), t0 + zeit) : g.gain.linearRampToValueAtTime(wert, t0 + zeit);
  },
  rauschQuelle(t, dauer) { const q = this.ctx.createBufferSource(); q.buffer = this.rauschen; q.loop = true; q.start(t, Math.random() * .5); q.stop(t + dauer + .05); return q; },
  tiefschlag(t, laut, dauer, ziel) {
    const o = this.ctx.createOscillator(), g = this.ctx.createGain();
    o.frequency.setValueAtTime(95, t); o.frequency.exponentialRampToValueAtTime(27, t + .7);
    g.gain.setValueAtTime(laut, t); g.gain.exponentialRampToValueAtTime(.0001, t + dauer); o.connect(g); g.connect(ziel); o.start(t); o.stop(t + dauer + .05);
    const q = this.rauschQuelle(t, .12), f = this.ctx.createBiquadFilter(), gk = this.ctx.createGain(); f.type = "lowpass"; f.frequency.value = 1400;
    gk.gain.setValueAtTime(laut * .6, t); gk.gain.exponentialRampToValueAtTime(.0001, t + .1); q.connect(f); f.connect(gk); gk.connect(ziel);
  },
  blechakkord(t, dauer, ziel) {
    const f = this.ctx.createBiquadFilter(), w = this.ctx.createWaveShaper(), g = this.ctx.createGain(), kurve = new Float32Array(1024);
    for (let i = 0; i < 1024; i++) { const x = i / 511.5 - 1; kurve[i] = Math.tanh(x * 3.2); }
    w.curve = kurve; f.type = "lowpass"; f.Q.value = 2.5;
    f.frequency.setValueAtTime(160, t); f.frequency.exponentialRampToValueAtTime(1500, t + .35); f.frequency.exponentialRampToValueAtTime(260, t + dauer);
    g.gain.setValueAtTime(.0001, t); g.gain.linearRampToValueAtTime(.2, t + .09); g.gain.setValueAtTime(.2, t + .9); g.gain.exponentialRampToValueAtTime(.0001, t + dauer);
    f.connect(w); w.connect(g); g.connect(ziel);
    for (const m of [33, 40, 45, 52]) for (const v of [-11, 0, 11]) { const o = this.ctx.createOscillator(); o.type = "sawtooth"; o.frequency.value = this.note(m); o.detune.value = v; o.connect(f); o.start(t); o.stop(t + dauer + .05); }
  },
  auftaktKlang(t0, D) {
    const ctx = this.ctx, aus = ctx.createGain(); aus.gain.value = .9; aus.connect(this.bus); aus.connect(this.hall());
    { /* Grollen: tiefes Rauschen schwillt an und hält bis zum Schluss */
      const q = this.rauschQuelle(t0, D), f = ctx.createBiquadFilter(), g = ctx.createGain(); f.type = "lowpass";
      f.frequency.setValueAtTime(70, t0); f.frequency.exponentialRampToValueAtTime(380, t0 + 2.2); f.frequency.exponentialRampToValueAtTime(110, t0 + D);
      this.huelle(g, t0, [[1.8, .45], [3, .22], [D - 1, .32], [D, .0001, "exp"]]); q.connect(f); f.connect(g); g.connect(aus);
    }
    this.tiefschlag(t0 + .35, 1.1, 2.4, aus);
    this.blechakkord(t0 + .4, 3.3, aus);
    { /* Rauschen mit dem Glanz, wandert von links nach rechts */
      const q = this.rauschQuelle(t0 + 1.8, 1.7), f = ctx.createBiquadFilter(), p = ctx.createStereoPanner(), g = ctx.createGain();
      f.type = "bandpass"; f.Q.value = 1.4; f.frequency.setValueAtTime(500, t0 + 1.9); f.frequency.exponentialRampToValueAtTime(6500, t0 + 3.2);
      p.pan.setValueAtTime(-1, t0 + 1.9); p.pan.linearRampToValueAtTime(1, t0 + 3.2);
      this.huelle(g, t0, [[1.9, .0001], [2.7, .34], [3.4, .0001, "exp"]]); q.connect(f); f.connect(p); p.connect(g); g.connect(aus);
    }
    for (const [hz, v] of [[2093, 0], [3136, .07], [4186, .14], [2637, .22]]) {
      /* Glitzern am PRO */
      const o = ctx.createOscillator(), g = ctx.createGain(), t = t0 + 3.05 + v; o.frequency.value = hz;
      g.gain.setValueAtTime(.0001, t); g.gain.linearRampToValueAtTime(.11, t + .01); g.gain.exponentialRampToValueAtTime(.0001, t + 1.7); o.connect(g); g.connect(aus); o.start(t); o.stop(t + 1.75);
    }
    { /* Anstieg vor dem Einsatz: Rauschen und ein steigender Ton */
      const a = t0 + D - 2.7, e = t0 + D - .8, q = this.rauschQuelle(a, 2), f = ctx.createBiquadFilter(), g = ctx.createGain();
      f.type = "highpass"; f.frequency.setValueAtTime(700, a); f.frequency.exponentialRampToValueAtTime(9000, e);
      g.gain.setValueAtTime(.02, a); g.gain.linearRampToValueAtTime(.3, e); g.gain.linearRampToValueAtTime(.0001, e + .03); q.connect(f); f.connect(g); g.connect(aus);
      const o = ctx.createOscillator(), lp = ctx.createBiquadFilter(), go = ctx.createGain(); o.type = "sawtooth"; lp.type = "lowpass"; lp.frequency.value = 2200;
      o.frequency.setValueAtTime(110, a); o.frequency.exponentialRampToValueAtTime(880, e);
      go.gain.setValueAtTime(.03, a); go.gain.linearRampToValueAtTime(.12, e); go.gain.linearRampToValueAtTime(.0001, e + .03); o.connect(lp); lp.connect(go); go.connect(aus); o.start(a); o.stop(e + .05);
    }
    { /* Schlusstreffer mit Becken */
      const t = t0 + D - .8; this.tiefschlag(t, 1.25, 2.6, aus);
      const q = this.rauschQuelle(t, 2.4), f = ctx.createBiquadFilter(), g = ctx.createGain(); f.type = "highpass"; f.frequency.value = 3200;
      g.gain.setValueAtTime(.45, t); g.gain.exponentialRampToValueAtTime(.0001, t + 2.3); q.connect(f); f.connect(g); g.connect(aus);
    }
  },
  note: (m) => 440 * Math.pow(2, (m - 69) / 12),
};

/* ═══════════ Auswertung: Bänder, Hüllkurven, Schlag und Tempo ═══════════ */
const hoeren = {
  bass: 0, mitte: 0, hoehe: 0, gesamt: 0, spitzen: [1e-3, 1e-3, 1e-3], vorBass: 0, fluss: [], schlag: 0, pulse: 0,
  abstaende: [], bpm: 0, letzterSchlag: 0, phase: 0, zaehler: 0, spektrum: new Float32Array(48), frei: true, energie: 0,

  band(von, bis) {
    const d = klang.daten, hz = klang.ctx.sampleRate / klang.analysator.fftSize;
    const a = Math.max(1, Math.floor(von / hz)), b = Math.min(d.length - 1, Math.ceil(bis / hz));
    let s = 0; for (let i = a; i <= b; i++) s += d[i] * d[i]; return Math.sqrt(s / (b - a + 1)) / 255;
  },
  /* Werte werden an ihrer eigenen jüngsten Spitze gemessen: leise wie laute Musik füllen den Bereich */
  norm(i, v) { this.spitzen[i] = Math.max(v, this.spitzen[i] * .9975, .04); return Math.min(1, v / this.spitzen[i]); },

  schritt(jetzt, dt) {
    let roh = [0, 0, 0];
    if (klang.ctx && klang.laeuft) {
      klang.lesen();
      roh = [this.band(35, 140), this.band(140, 2000), this.band(2000, 11000)];
      const hz = klang.ctx.sampleRate / klang.analysator.fftSize;
      for (let i = 0; i < 48; i++) {
        const f0 = 40 * Math.pow(400, i / 48), f1 = 40 * Math.pow(400, (i + 1) / 48);
        let m = 0; for (let j = Math.floor(f0 / hz); j <= Math.ceil(f1 / hz); j++) m = Math.max(m, klang.daten[j] || 0);
        this.spektrum[i] += ((m / 255) - this.spektrum[i]) * (m / 255 > this.spektrum[i] ? .6 : .12);
      }
    } else for (let i = 0; i < 48; i++) this.spektrum[i] *= .9;
    const n = roh.map((v, i) => this.norm(i, v));
    const glatt = (alt, neu, auf, ab) => alt + (neu - alt) * (neu > alt ? auf : ab);
    this.bass = glatt(this.bass, n[0], .55, .14); this.mitte = glatt(this.mitte, n[1], .4, .08); this.hoehe = glatt(this.hoehe, n[2], .6, .2);
    this.energie = glatt(this.energie, (roh[0] + roh[1]) * 2, .02, .01);

    /* Schlag: der Bass springt deutlich über seinen Verlauf der letzten Sekunde */
    const fluss = Math.max(0, n[0] - this.vorBass); this.vorBass = n[0];
    this.fluss.push(fluss); if (this.fluss.length > 60) this.fluss.shift();
    const mittel = this.fluss.reduce((a, b) => a + b, 0) / this.fluss.length;
    const streu = Math.sqrt(this.fluss.reduce((a, b) => a + (b - mittel) ** 2, 0) / this.fluss.length);
    const periode = 60 / (this.bpm || 110);
    if (fluss > mittel + 1.6 * streu && fluss > .08 && n[0] > .45 && jetzt - this.letzterSchlag > .28) {
      const abstand = jetzt - this.letzterSchlag;
      if (abstand < 2) { this.abstaende.push(abstand); if (this.abstaende.length > 16) this.abstaende.shift(); this.tempoSchaetzen(); }
      this.letzterSchlag = jetzt; this.phase = 0; this.zaehler++; this.pulse = Math.min(1, .55 + n[0] * .6); this.frei = false;
    } else {
      /* ohne erkannten Schlag läuft die Uhr frei weiter, damit die Bewegung im Takt bleibt (sanfter) */
      this.phase += dt / periode;
      if (this.phase >= 1) { this.phase -= 1; if (jetzt - this.letzterSchlag > periode * 1.6) { this.zaehler++; this.pulse = Math.max(this.pulse, .25); this.frei = true; } }
    }
    this.pulse *= Math.exp(-dt * 7);
  },
  tempoSchaetzen() {
    const a = [...this.abstaende].map((x) => { let b = 60 / x; while (b < 80) b *= 2; while (b > 180) b /= 2; return b; }).sort((x, y) => x - y);
    const m = a[Math.floor(a.length / 2)]; this.bpm = this.bpm ? this.bpm + (m - this.bpm) * .25 : m;
  },
};


/* ═══════════ Bühne: Lichtebene in halber Auflösung (weicher Strahl), Dunst, scharfe Ebene ═══════════ */
const c = leinwand.getContext("2d");
const ebene = document.createElement("canvas"), l = ebene.getContext("2d");
const coverLeinwand = document.createElement("canvas"); coverLeinwand.width = coverLeinwand.height = 512;
let W = 0, H = 0, DPR = 1; const LS = .5;
function groesse() {
  DPR = Math.min(devicePixelRatio || 1, 2); W = leinwand.clientWidth || innerWidth; H = leinwand.clientHeight || innerHeight;
  leinwand.width = Math.round(W * DPR); leinwand.height = Math.round(H * DPR); ebene.width = Math.ceil(W * LS); ebene.height = Math.ceil(H * LS);
}
groesse();

/* ═══════════ Rauschen: Gitterwerte mit weicher Überblendung; kachelbar für Texturen, endlos für Bewegung ═══════════ */
const sanft = (x) => x * x * (3 - 2 * x);
const ZUFALL = Float32Array.from({ length: 4096 }, Math.random);
const PERM = Uint16Array.from({ length: 4096 }, (_, i) => i);
for (let i = 4095; i > 0; i--) { const j = Math.floor(Math.random() * (i + 1)); [PERM[i], PERM[j]] = [PERM[j], PERM[i]]; }
const gitter = (x, y) => ZUFALL[PERM[(PERM[x & 4095] + y) & 4095]];
function rausch(x, y) {
  const xi = Math.floor(x), yi = Math.floor(y), u = sanft(x - xi), v = sanft(y - yi);
  const a = gitter(xi, yi), b = gitter(xi + 1, yi), c0 = gitter(xi, yi + 1), d = gitter(xi + 1, yi + 1);
  return a + (b - a) * u + (c0 - a) * v + (a - b - c0 + d) * u * v;
}
/* dritte Achse ist die Zeit: zwei verschobene Ebenen werden weich überblendet, nichts wiederholt sich */
function rausch3(x, y, z) {
  const zi = Math.floor(z), u = sanft(z - zi);
  const a = rausch(x + zi * 17.13, y + zi * 31.71), b = rausch(x + (zi + 1) * 17.13, y + (zi + 1) * 31.71);
  return a + (b - a) * u;
}
function fbm(x, y, z, okt = 3) { let s = 0, a = .5, n = 0; for (let i = 0; i < okt; i++) { s += a * rausch3(x, y, z); n += a; x *= 2.03; y *= 2.03; z *= 1.6; a *= .5; } return s / n; }
/* Kachelbare Textur: jede Oktave hat ein Gitter, das an den Rändern umläuft; Werte 0..1 gehen an die Farbfunktion */
function kachelTextur(n, oktaven, farbeVon) {
  const k = document.createElement("canvas"); k.width = k.height = n; const g = k.getContext("2d"), bildDaten = g.createImageData(n, n), d = bildDaten.data;
  const ebenen = oktaven.map(([p, a]) => ({ p, a, w: Float32Array.from({ length: p * p }, Math.random) })), summe = oktaven.reduce((x, [, a]) => x + a, 0);
  for (let y = 0; y < n; y++) for (let x = 0; x < n; x++) {
    let v = 0;
    for (const e of ebenen) {
      const fx = x / n * e.p, fy = y / n * e.p, xi = Math.floor(fx), yi = Math.floor(fy), u = sanft(fx - xi), vv = sanft(fy - yi);
      const x1 = (xi + 1) % e.p, y1 = (yi + 1) % e.p;
      const a = e.w[yi * e.p + xi], b = e.w[yi * e.p + x1], c0 = e.w[y1 * e.p + xi], dd = e.w[y1 * e.p + x1];
      v += e.a * (a + (b - a) * u + (c0 - a) * vv + (a - b - c0 + dd) * u * vv);
    }
    const f = farbeVon(v / summe), i = (y * n + x) * 4; d[i] = f[0]; d[i + 1] = f[1]; d[i + 2] = f[2]; d[i + 3] = f[3];
  }
  g.putImageData(bildDaten, 0, 0); return k;
}
/* Textur als Muster über die ganze Fläche: läuft nahtlos um, keine Kanten und keine Fugen zwischen Kacheln */
function musterFlaeche(g, textur, x, y, mass, alpha, w, h) {
  const m = g.createPattern(textur, "repeat"); m.setTransform(new DOMMatrix().translateSelf(x, y).scaleSelf(mass / textur.width));
  g.globalAlpha = alpha; g.fillStyle = m; g.fillRect(0, 0, w, h); g.globalAlpha = 1;
}
const klemme = (v) => v < 0 ? 0 : v > 1 ? 1 : v;
/* dasselbe als Zahlenfeld 0..1 zum schnellen Nachschlagen (Feuer, Tunnel) */
function kachelFeld(n, oktaven) { const k = kachelTextur(n, oktaven, (v) => [v * 255, 0, 0, 255]), d = k.getContext("2d").getImageData(0, 0, n, n).data, z = new Float32Array(n * n); for (let i = 0; i < n * n; i++) z[i] = d[i * 4] / 255; return z; }
const DUNST = kachelTextur(256, [[4, .5], [8, .3], [16, .2], [32, .1]], (v) => [0, 0, 0, klemme((v - .2) * 1.4) * 255]);
function dunstAuf(t, staerke) {
  /* Dunst nimmt Licht weg, wo er dicht ist: der Strahl wirkt wie in echtem Nebel */
  if (staerke <= 0) return;
  l.save(); l.globalCompositeOperation = "destination-out";
  const s = Math.max(ebene.width, ebene.height) * 1.2;
  musterFlaeche(l, DUNST, -t * 9, -t * 4, s, staerke, ebene.width, ebene.height);
  l.restore();
}

/* Ein Lichtkegel: Linse mit Breite, Kegel läuft über die Länge in Transparenz aus; Kern, Körper und Hof */
function kegel(g, x, y, winkel, breite, laenge, farbe, staerke, linse = 6) {
  /* Fünf Schichten von außen nach innen: quer zum Strahl nimmt das Licht ab wie bei einem echten Kegel im Dunst,
     längs läuft es zum Ende hin in Transparenz aus */
  const nx = -Math.sin(winkel), ny = Math.cos(winkel), ex = Math.cos(winkel), ey = Math.sin(winkel);
  for (let k = 0; k < 9; k++) {
    const b = 3.4 * Math.pow(.74, k), a = .022 + k * .011;
    const w = breite * b, gr = g.createLinearGradient(x, y, x + ex * laenge, y + ey * laenge);
    gr.addColorStop(0, rgba(farbe, a * staerke)); gr.addColorStop(.1, rgba(farbe, a * staerke * .9));
    gr.addColorStop(.35, rgba(farbe, a * staerke * .5)); gr.addColorStop(.62, rgba(farbe, a * staerke * .18));
    gr.addColorStop(.85, rgba(farbe, a * staerke * .04)); gr.addColorStop(1, rgba(farbe, 0));
    const r0 = linse * Math.min(1.6, .5 + b * .4);
    g.fillStyle = gr; g.beginPath();
    g.moveTo(x + nx * r0, y + ny * r0);
    g.lineTo(x + Math.cos(winkel + w) * laenge, y + Math.sin(winkel + w) * laenge);
    g.lineTo(x + Math.cos(winkel - w) * laenge, y + Math.sin(winkel - w) * laenge);
    g.lineTo(x - nx * r0, y - ny * r0); g.closePath(); g.fill();
  }
  const r = linse * 3.4, rg = g.createRadialGradient(x, y, 0, x, y, r);
  rg.addColorStop(0, rgba(farbe, .9 * Math.min(1, staerke + .2))); rg.addColorStop(.35, rgba(farbe, .45 * staerke)); rg.addColorStop(1, rgba(farbe, 0));
  g.fillStyle = rg; g.beginPath(); g.arc(x, y, r, 0, Math.PI * 2); g.fill();
}
/* Gehäuse eines Scheinwerfers (scharfe Ebene), richtet sich mit dem Strahl aus */
function scheinwerfer(x, y, winkel, farbe, an) {
  /* Halterung an der Traverse, dann der drehbare Kopf */
  c.save(); c.strokeStyle = "#2a2e35"; c.lineWidth = 4; c.beginPath(); c.moveTo(x, 0); c.lineTo(x, y); c.stroke();
  c.fillStyle = "#1a1c20"; c.beginPath(); c.arc(x, y, 7, 0, Math.PI * 2); c.fill(); c.restore();
  c.save(); c.translate(x, y); c.rotate(winkel);
  const k = c.createLinearGradient(0, -14, 0, 14); k.addColorStop(0, "#3a3f47"); k.addColorStop(.5, "#1d2025"); k.addColorStop(1, "#0d0e11");
  c.fillStyle = k; c.beginPath(); c.roundRect(-34, -14, 40, 28, 5); c.fill();
  c.fillStyle = "#08090b"; c.beginPath(); c.roundRect(4, -12, 6, 24, 2); c.fill();
  const lg = c.createRadialGradient(8, 0, 0, 8, 0, 11); lg.addColorStop(0, rgba(farbe, .9 * an)); lg.addColorStop(.7, rgba(farbe, .5 * an)); lg.addColorStop(1, rgba(farbe, .05));
  c.fillStyle = lg; c.beginPath(); c.ellipse(8, 0, 3.5, 10.5, 0, 0, Math.PI * 2); c.fill();
  c.restore();
}

/* Eigene Lagen für Laser und Kunstnebel (halbe Auflösung wie die Lichtebene) */
const laserLage = document.createElement("canvas"); laserLage.ctx = laserLage.getContext("2d");
const rauchLage = document.createElement("canvas"); rauchLage.ctx = rauchLage.getContext("2d");
function lageGroesse(w, h) { for (const k of [laserLage, rauchLage]) if (k.width !== w || k.height !== h) { k.width = w; k.height = h; } }
const weissNebel = (schwelle, kontrast) => (v) => [255, 255, 255, klemme((v - schwelle) * kontrast) * 255];
const RAUCH_A = kachelTextur(256, [[3, .5], [6, .35], [12, .2], [24, .1]], weissNebel(.32, 1.9));
const RAUCH_B = kachelTextur(256, [[4, .5], [8, .3], [16, .2], [32, .12]], weissNebel(.36, 2));
const GLUT = kachelTextur(128, [[3, .5], [6, .35], [12, .25], [24, .12]], (v) => { const a = klemme((v - .36) * 3); return [255, 70 + 150 * a * a, 15 + 70 * a * a * a, a * 255]; });
const RAUCH_C = kachelTextur(256, [[5, .5], [10, .3], [20, .2], [40, .1]], weissNebel(-.1, 1.25));

/* ═══════════ Effekte ═══════════ */
/* zustand: von außen (gespeicherte Wahl) */
const STAERKE = [{ id: "ruhig", k: .55 }, { id: "mittel", k: .8 }, { id: "voll", k: 1 }];
function farben() { const p = PALETTEN[zustand.palette]; return (p.farben ? p.farben.map(rgb) : zustand.coverFarben); }
/* Farbe Nummer i wechselt alle acht Schläge weich zur nächsten der Palette */
function farbe(i) {
  const f = farben(), schritt = Math.floor(hoeren.zaehler / 8), k = Math.min(1, ((hoeren.zaehler % 8) + hoeren.phase) / 1.5);
  return mische(f[(i + schritt - 1 + f.length * 9) % f.length], f[(i + schritt) % f.length], k);
}
const EFFEKTE = [
  { id: "kreuzlicht", gruppe: "effekt", symbol: "lightbulb",
    malen(t, s) {
      const w = ebene.width, h = ebene.height, lang = Math.hypot(w, h) * 1.15, schwung = (hoeren.zaehler + hoeren.phase) / 8 * Math.PI;
      for (const seite of [0, 1]) for (let i = 0; i < 3; i++) {
        const x = seite ? w * (.965 - i * .045) : w * (.035 + i * .045), y = h * (.035 + (i === 1 ? .012 : 0));
        const basis = seite ? Math.PI - .62 - i * .2 : .62 + i * .2;
        const winkel = basis + (seite ? -1 : 1) * (Math.sin(schwung + i * 1.3 + seite * 2) * .32 + hoeren.mitte * .06);
        const hell = (.42 + hoeren.bass * .5 + hoeren.pulse * .35) * s * (i === 1 ? 1 : .8);
        kegel(l, x + Math.cos(winkel) * 7, y + Math.sin(winkel) * 7, winkel, .06 + hoeren.bass * .02, lang, farbe(seite * 2 + (i === 1 ? 1 : 0)), hell, 5);
        EFFEKTE[0].lampen.push([x / LS, y / LS, winkel, farbe(seite * 2 + (i === 1 ? 1 : 0)), Math.min(1, hell + .2)]);
      }
    },
    lampen: [],
    scharf() { for (const [x, y, w, f, a] of this.lampen) scheinwerfer(x, y, w, f, a); this.lampen.length = 0; } },

  { id: "lauflicht", gruppe: "effekt", symbol: "bars-staggered",
    malen(t, s) {
      const w = ebene.width, h = ebene.height, n = 8, muster = Math.floor(hoeren.zaehler / 16) % 4, z = hoeren.zaehler;
      for (let i = 0; i < n; i++) {
        const x = w * (i + .5) / n, pos = z % (2 * n - 2), aktiv = pos < n ? pos : 2 * n - 2 - pos;
        let an;
        if (muster === 0) an = i === aktiv ? 1 : Math.abs(i - aktiv) === 1 ? .35 : .08;
        else if (muster === 1) an = (i + z) % 2 ? 1 : .1;
        else if (muster === 2) an = Math.abs(i - 3.5) <= (z % 4) + .5 ? 1 : .08;
        else an = .55 + hoeren.bass * .45;
        an = Math.max(an * (.75 + hoeren.pulse * .45), .1) * s;
        const neig = Math.sin((z + hoeren.phase) / 4 * Math.PI + i * .5) * .12;
        kegel(l, x, h * .045, Math.PI / 2 + neig, .09, h * 1.45, farbe(i % 2 ? 1 : 0), an, 6);
        this.lampen.push([x / LS, h * .045 / LS, Math.PI / 2 + neig, farbe(i % 2 ? 1 : 0), Math.min(1, an + .15)]);
      }
    },
    lampen: [],
    scharf() { for (const [x, y, w, f, a] of this.lampen) scheinwerfer(x, y, w, f, a); this.lampen.length = 0; } },

  { id: "laserfaecher", gruppe: "effekt", symbol: "burst",
    malen(t, s) {
      const w = ebene.width, h = ebene.height, n = 14, lang = Math.hypot(w, h);
      const offen = .55 + hoeren.bass * .45, dreh = Math.sin((hoeren.zaehler + hoeren.phase) / 8 * Math.PI) * .35;
      l.lineCap = "round";
      for (const [x, y, basis, fi] of [[w / 2, h * 1.02, -Math.PI / 2, 0], [w / 2, -h * .02, Math.PI / 2, 1]]) {
        if (fi === 1 && hoeren.mitte < .35) continue;
        for (let i = 0; i < n; i++) {
          const a = basis + dreh * (fi ? -1 : 1) + (i / (n - 1) - .5) * 2.1 * offen, f = farbe(fi + (i % 3 === 0 ? 2 : 0));
          const flackern = .7 + .3 * Math.sin(t * 40 + i * 7) * hoeren.hoehe;
          const ex = x + Math.cos(a) * lang, ey = y + Math.sin(a) * lang, gr = l.createLinearGradient(x, y, ex, ey);
          gr.addColorStop(0, rgba(f, .95 * s * flackern)); gr.addColorStop(.6, rgba(f, .35 * s * flackern)); gr.addColorStop(1, rgba(f, 0));
          l.strokeStyle = gr; l.lineWidth = 4.5; l.globalAlpha = .25; l.beginPath(); l.moveTo(x, y); l.lineTo(ex, ey); l.stroke();
          l.lineWidth = 1.2; l.globalAlpha = 1; l.stroke();
        }
      }
      l.globalAlpha = 1;
    } },

  { id: "spiegelkugel", gruppe: "effekt", symbol: "globe",
    punkte: null, dreh: 0, tempo: 0, glanz: 0,
    /* Drehung nur aus Zeit mal Geschwindigkeit; die Geschwindigkeit folgt dem Tempo weich (Sekunden), nie dem einzelnen Schlag */
    drehen(dt) {
      const ziel = .1 + Math.min(1, (hoeren.bpm || 100) / 140) * .1;
      this.tempo += (ziel - this.tempo) * Math.min(1, dt * .5);
      this.dreh = (this.dreh + this.tempo * dt) % (Math.PI * 2);
      this.glanz += ((.5 + hoeren.hoehe * .3 + hoeren.pulse * .25) - this.glanz) * Math.min(1, dt * 6);
    },
    malen(t, s, dt) {
      const w = ebene.width, h = ebene.height;
      if (!this.punkte) { this.punkte = []; for (let i = 0; i < 220; i++) this.punkte.push([Math.random() * Math.PI * 2, Math.acos(Math.random() * 1.6 - .8), Math.random()]); }
      this.drehen(dt);
      kegel(l, -w * .02, h * .1, Math.atan2(h * .12 - h * .1, w * .5), .012, w * .52, farbe(1), .5 * s, 3);
      for (const [lon, lat, z] of this.punkte) {
        const a = lon + this.dreh, x = Math.cos(a) * Math.sin(lat), tiefe = Math.sin(a) * Math.sin(lat);
        if (tiefe < -.25) continue;
        /* Punkte kommen am Rand weich herein und gehen weich hinaus */
        const rand = Math.min(1, (tiefe + .25) / .45);
        const px = w / 2 + x * w * .62, py = h * .12 + (Math.cos(lat) + .9) * h * .55, r = (2 + z * 2.5) * (.6 + Math.max(0, tiefe) * .6);
        const f = farbe(Math.floor(z * 4)), hell = (.35 + .65 * Math.abs(Math.sin(t * 1.3 + z * 30))) * this.glanz * s * rand;
        const g = l.createRadialGradient(px, py, 0, px, py, r * 2.2); g.addColorStop(0, rgba(f, hell)); g.addColorStop(.45, rgba(f, hell * .55)); g.addColorStop(1, rgba(f, 0));
        l.fillStyle = g; l.beginPath(); l.ellipse(px, py, r * 2.2 * (1 + Math.abs(x) * .6), r * 2.2, 0, 0, Math.PI * 2); l.fill();
      }
    },
    scharf(t, s) {
      /* die Kugel selbst: Facetten aus Spiegelplättchen */
      const x = W / 2, y = H * .12, r = Math.min(W, H) * .055;
      c.save(); c.strokeStyle = "rgba(160,170,185,.5)"; c.lineWidth = 1.2; c.beginPath(); c.moveTo(x, 0); c.lineTo(x, y - r); c.stroke();
      c.beginPath(); c.arc(x, y, r, 0, Math.PI * 2); c.clip();
      const g = c.createRadialGradient(x - r * .35, y - r * .35, r * .1, x, y, r); g.addColorStop(0, "#9aa3ad"); g.addColorStop(.6, "#3a3f46"); g.addColorStop(1, "#14161a");
      c.fillStyle = g; c.fillRect(x - r, y - r, r * 2, r * 2);
      /* Plättchen rund um die ganze Kugel; jedes behält seinen Platz und wandert mit dem Winkel nach vorn und hinten */
      const reihen = 12, k = this.dreh;
      for (let j = 1; j < reihen; j++) {
        const lat = j / reihen * Math.PI, ring = Math.sin(lat), n = Math.max(6, Math.round(24 * ring));
        for (let i = 0; i < n; i++) {
          const lon = i / n * Math.PI * 2 + k, tiefe = Math.sin(lon) * ring;
          if (tiefe < 0) continue;
          const px = x + Math.cos(lon) * ring * r, py = y - Math.cos(lat) * r;
          const breit = (Math.PI * 2 / n) * ring * r * Math.max(.15, Math.sin(lon)) * .82, hoch = Math.PI / reihen * r * .82;
          const licht = Math.max(0, Math.sin(lon * 3 + j * 1.7 + t * .4)) * .55 * Math.sin(lon);
          c.fillStyle = rgba(mische([90, 95, 105], farbe((i + j) % 4), .45), .3 + licht);
          c.fillRect(px - breit / 2, py - hoch / 2, breit, hoch);
        }
      }
      c.restore();
    } },

  { id: "spektrum", gruppe: "effekt", symbol: "chart-simple",
    spitzen: new Float32Array(48),
    verlauf(i, n) { const f = farben(), p = i / (n - 1) * (f.length - 1), a = Math.floor(p); return mische(f[a], f[Math.min(f.length - 1, a + 1)], p - a); },
    malen(t, s) {
      const w = ebene.width, h = ebene.height, n = 48, bw = w / n;
      for (let i = 0; i < n; i++) {
        const v = hoeren.spektrum[i] ** 1.4, f = this.verlauf(i, n), hoch = v * h * .7;
        const g = l.createLinearGradient(0, h * .82, 0, h * .82 - hoch * 1.3); g.addColorStop(0, rgba(f, .3 * s)); g.addColorStop(1, rgba(f, 0));
        l.fillStyle = g; l.fillRect(i * bw - bw * .5, h * .82 - hoch * 1.3, bw * 2, hoch * 1.3);
      }
    },
    scharf(t, s) {
      const n = 48, rand = Math.max(24, W * .06), bw = (W - rand * 2) / n, zellen = 32, boden = H * .8, zh = (H * .5) / zellen, luecke = Math.max(2, bw * .18);
      for (let i = 0; i < n; i++) {
        const v = hoeren.spektrum[i] ** 1.4, an = Math.round(v * zellen), f = this.verlauf(i, n);
        this.spitzen[i] = Math.max(an, this.spitzen[i] - .12);
        const spitze = Math.floor(this.spitzen[i]);
        for (let z = 0; z < zellen; z++) {
          const y = boden - (z + 1) * zh, oben = z / zellen, x = rand + i * bw + luecke / 2;
          const fz = oben > .84 ? rgb("#ff1a0d") : oben > .68 ? rgb("#ff9900") : f;
          const leuchtet = z < an || (z === spitze && spitze > 0);
          c.fillStyle = leuchtet ? rgba(fz, .95 * s) : "rgba(255,255,255,.03)";
          c.fillRect(x, y + 1, bw - luecke, zh - 2);
          /* Spiegelung auf dem Boden, schwach und kurz */
          if (leuchtet && z < 8) { c.fillStyle = rgba(fz, .16 * s * (1 - z / 8)); c.fillRect(x, boden + z * zh + 1 + 6, bw - luecke, zh - 2); }
        }
      }
    } },

  { id: "farbnebel", gruppe: "chill", symbol: "cloud",
    malen(t, s) {
      const w = ebene.width, h = ebene.height;
      l.globalCompositeOperation = "lighter";
      for (let i = 0; i < 6; i++) {
        const x = w * (.5 + .42 * Math.sin(t * .11 * (1 + i * .17) + i * 2.1)), y = h * (.5 + .38 * Math.cos(t * .09 * (1 + i * .13) + i * 1.3));
        const r = Math.min(w, h) * (.35 + .1 * Math.sin(t * .3 + i)) * (1 + hoeren.bass * .35 + hoeren.pulse * .15), f = farbe(i % 4);
        const g = l.createRadialGradient(x, y, 0, x, y, r); g.addColorStop(0, rgba(f, .55 * s * (.6 + hoeren.mitte * .5))); g.addColorStop(.5, rgba(f, .14 * s)); g.addColorStop(1, rgba(f, 0));
        l.fillStyle = g; l.beginPath(); l.arc(x, y, r, 0, Math.PI * 2); l.fill();
      }
    } },

  { id: "cover", gruppe: "chill", symbol: "compact-disc",
    malen(t, s) {
      const w = ebene.width, h = ebene.height, x = w / 2, y = h * .45, n = 18, lang = Math.hypot(w, h) * .7;
      for (let i = 0; i < n; i++) {
        const a = i / n * Math.PI * 2 + t * .06, f = farbe(i % 4);
        kegel(l, x, y, a, .045, lang, f, (.22 + hoeren.spektrum[Math.floor(i / n * 40)] * .5) * s, 2);
      }
    },
    scharf(t, s, dt) {
      const r = Math.min(W, H) * .2 * (1 + hoeren.bass * .03 + hoeren.pulse * .02), x = W / 2, y = H * .45, n = 96;
      for (let i = 0; i < n; i++) {
        const a = i / n * Math.PI * 2 - Math.PI / 2, v = hoeren.spektrum[Math.floor((i < n / 2 ? i : n - i) / (n / 2) * 44)];
        const r1 = r * 1.08, r2 = r1 + 8 + v * r * .55, f = farbe(Math.floor(i / n * 4));
        c.strokeStyle = rgba(f, .9 * s); c.lineWidth = Math.max(2, r * 2 * Math.PI / n * .55); c.lineCap = "butt";
        c.beginPath(); c.moveTo(x + Math.cos(a) * r1, y + Math.sin(a) * r1); c.lineTo(x + Math.cos(a) * r2, y + Math.sin(a) * r2); c.stroke();
      }
      /* Plattendrehung aus der Zeit, läuft beim Start und Halt weich an und aus */
      this.tempo = (this.tempo || 0) + ((klang.laeuft ? .27 : 0) - (this.tempo || 0)) * Math.min(1, dt * 2);
      this.dreh = ((this.dreh || 0) + this.tempo * dt) % (Math.PI * 2);
      c.save(); c.shadowColor = "rgba(0,0,0,.7)"; c.shadowBlur = 40; c.shadowOffsetY = 14;
      c.fillStyle = "#08090b"; c.beginPath(); c.arc(x, y, r, 0, Math.PI * 2); c.fill(); c.restore();
      c.save(); c.translate(x, y); c.rotate(this.dreh); c.beginPath(); c.arc(0, 0, r * .98, 0, Math.PI * 2); c.clip();
      c.drawImage(coverLeinwand, -r, -r, r * 2, r * 2);
      /* Rillen und Mittelloch wie bei einer Platte */
      c.strokeStyle = "rgba(0,0,0,.22)"; c.lineWidth = 1; for (let rr = r * .3; rr < r; rr += r * .045) { c.beginPath(); c.arc(0, 0, rr, 0, Math.PI * 2); c.stroke(); }
      const glanz = c.createLinearGradient(-r, -r, r, r); glanz.addColorStop(0, "rgba(255,255,255,.12)"); glanz.addColorStop(.5, "rgba(255,255,255,0)"); glanz.addColorStop(1, "rgba(255,255,255,.06)");
      c.rotate(-this.dreh); c.fillStyle = glanz; c.fillRect(-r, -r, r * 2, r * 2);
      c.fillStyle = "#0b0d10"; c.beginPath(); c.arc(0, 0, r * .045, 0, Math.PI * 2); c.fill(); c.restore();
    } },

  { id: "funken", gruppe: "effekt", symbol: "star",
    teile: [], letzter: -1,
    malen(t, s, dt) {
      const w = ebene.width, h = ebene.height;
      if (hoeren.zaehler !== this.letzter) {
        this.letzter = hoeren.zaehler;
        const stark = hoeren.pulse > .5, quellen = stark ? 3 : 1;
        for (let q = 0; q < quellen; q++) {
          const x = w * (.15 + Math.random() * .7), f = farbe(Math.floor(Math.random() * 4)), zahl = 40 + hoeren.bass * 60;
          for (let i = 0; i < zahl; i++) {
            const a = -Math.PI / 2 + (Math.random() - .5) * .9, v = h * (.6 + Math.random() * .9) * (.7 + hoeren.bass * .5);
            this.teile.push({ x, y: h, vx: Math.cos(a) * v, vy: Math.sin(a) * v, leben: .7 + Math.random() * .3, f, r: .8 + Math.random() * 1.2 });
          }
        }
      }
      if (hoeren.hoehe > .5) for (let i = 0; i < 4; i++) this.teile.push({ x: Math.random() * w, y: Math.random() * h * .7, vx: 0, vy: 8, leben: .5, f: farbe(2), r: 1.2 });
      l.globalCompositeOperation = "lighter"; l.lineCap = "round";
      for (const p of this.teile) {
        p.vy += h * .9 * dt; p.x += p.vx * dt; p.y += p.vy * dt; p.leben -= dt * .7;
        /* Funke als kurzer Strich in Flugrichtung: Kern dünn, Schein breit */
        const ax = p.x - p.vx * .035, ay = p.y - p.vy * .035;
        l.strokeStyle = rgba(p.f, p.leben * .35 * s); l.lineWidth = p.r * 3; l.beginPath(); l.moveTo(ax, ay); l.lineTo(p.x, p.y); l.stroke();
        l.strokeStyle = rgba(p.f, p.leben * s); l.lineWidth = p.r * .9; l.stroke();
      }
      this.teile = this.teile.filter((p) => p.leben > 0 && p.y < h + 20).slice(-1500);
    } },

  /* ═══ Laserkegel: Kegel aus feinen Laserstrahlen im Kunstnebel; sichtbar ist das Licht nur, wo Nebel steht ═══ */
  { id: "lasertunnel", gruppe: "effekt", dunst: 0, symbol: "circle-dot",
    dreh: 0, tempo: .1, offen: .75, ringe: [], schwaden: [], letzter: -1, letzterStoss: -99,
    malen(t, s, dt) {
      const w = ebene.width, h = ebene.height, lg = laserLage.ctx, r = rauchLage.ctx;
      lageGroesse(w, h);
      /* Nebel: Grunddunst, zwei Schichten, die gegeneinander ziehen, dazu Schwaden der Nebelmaschine */
      r.globalCompositeOperation = "source-over"; r.clearRect(0, 0, w, h);
      r.fillStyle = "rgba(255,255,255,.22)"; r.fillRect(0, 0, w, h);
      musterFlaeche(r, RAUCH_A, t * 11, -t * 5, w * 1.3, .75, w, h);
      musterFlaeche(r, RAUCH_B, -t * 7, -t * 9, w * .8, .55, w, h);
      if (hoeren.pulse > .85 && t - this.letzterStoss > 2.5) {
        this.letzterStoss = t;
        for (const seite of [0, 1]) this.schwaden.push({ x: seite ? w * 1.02 : -w * .02, y: h * .95, vx: (seite ? -1 : 1) * w * .22, vy: -h * .05, r: h * .12, leben: 1 });
      }
      for (const p of this.schwaden) {
        p.x += p.vx * dt; p.y += p.vy * dt; p.vx *= Math.exp(-dt * .6); p.r += h * .09 * dt; p.leben -= dt * .14;
        const g = r.createRadialGradient(p.x, p.y, 0, p.x, p.y, p.r);
        g.addColorStop(0, `rgba(255,255,255,${(.55 * p.leben).toFixed(3)})`); g.addColorStop(1, "rgba(255,255,255,0)");
        r.fillStyle = g; r.beginPath(); r.arc(p.x, p.y, p.r, 0, Math.PI * 2); r.fill();
      }
      this.schwaden = this.schwaden.filter((p) => p.leben > 0);
      /* Struktur in den ganzen Nebel: eine dritte Schicht nimmt dazwischen weg */
      r.globalCompositeOperation = "destination-in"; musterFlaeche(r, RAUCH_C, t * 4, -t * 13, w * 1.1, 1, w, h);
      r.globalCompositeOperation = "source-over";

      /* Tunnel: der Laser zieht einen Kreis so schnell, dass im Nebel eine durchgehende Lichthaut steht. Man blickt in den
         Kegel hinein: jeder Bildpunkt trifft die Haut in einer Tiefe (Abstand zur Mitte, perspektivisch), dort steht mehr
         oder weniger Nebel. Der Nebel zieht durch die Haut auf den Betrachter zu und dreht langsam mit */
      if (!this.feldA) {
        this.feldA = kachelFeld(256, [[4, .5], [8, .4], [16, .25], [32, .12]]); this.feldB = kachelFeld(128, [[3, .5], [6, .4], [12, .2]]);
        this.TB = 320; this.TH = 180; this.lage = document.createElement("canvas"); this.lage.width = this.TB; this.lage.height = this.TH;
        this.tg = this.lage.getContext("2d"); this.bildDaten = this.tg.createImageData(this.TB, this.TH);
      }
      const TB = this.TB, TH = this.TH, d = this.bildDaten.data, A = this.feldA, Bf = this.feldB;
      const cx = .5 + Math.sin(t * .23) * .06, cy = .46 + Math.cos(t * .17) * .06;
      this.offen += ((.75 + hoeren.bass * .35) - this.offen) * Math.min(1, dt * 5);
      this.tempo += ((.08 + hoeren.mitte * .12) - this.tempo) * Math.min(1, dt * 1.5);
      this.dreh += this.tempo * dt; this.fluss = (this.fluss || 0) + dt * (.55 + hoeren.bass * .5);
      const f0 = farbe(0), f1 = farbe(1), welle = hoeren.mitte * .025, seite = TB / TH;
      for (let y = 0; y < TH; y++) for (let x = 0; x < TB; x++) {
        const dx = (x / TB - cx) * seite, dy = y / TH - cy, winkel = Math.atan2(dy, dx);
        const r = Math.hypot(dx, dy) * (1 + welle * Math.sin(winkel * 5 + t * 1.3)) / this.offen + .012;
        const tiefe = .16 / r;
        /* Nebel auf der Haut: Umfang und Tiefe als Lage in zwei Kacheln, beide wandern verschieden */
        const u = (winkel / 6.2832 + .5 + this.dreh) * 256, v = (tiefe * 60 - this.fluss * 70);
        const ui = u & 255, vi = v & 255, ub = (u * .5 + 40) & 127, vb = (v * .45 + this.fluss * 9) & 127;
        const neb = A[vi * 256 + ui] * .65 + Bf[vb * 128 + ub] * .55;
        const dicht = neb > .42 ? Math.min(1, (neb - .42) * 2.4) : 0;
        /* flach gesehene Haut leuchtet stärker (mitten im Tunnel), ganz hinten verschluckt der Nebel das Licht */
        const hell = dicht * Math.min(1.6, .2 / r) * Math.exp(-tiefe * .09) + Math.exp(-r * 26) * 1.4;
        const k = klemme((tiefe - 1) * .12), i = (y * TB + x) * 4;
        d[i] = (f0[0] + (f1[0] - f0[0]) * k) * hell; d[i + 1] = (f0[1] + (f1[1] - f0[1]) * k) * hell; d[i + 2] = (f0[2] + (f1[2] - f0[2]) * k) * hell; d[i + 3] = 255;
      }
      this.tg.putImageData(this.bildDaten, 0, 0);
      l.globalAlpha = s; l.imageSmoothingQuality = "high"; l.drawImage(this.lage, 0, 0, w, h); l.globalAlpha = 1;
      /* Ringe: auf jeden Schlag läuft ein heller Lichtring durch den Tunnel auf den Betrachter zu */
      if (hoeren.zaehler !== this.letzter) { this.letzter = hoeren.zaehler; this.ringe.push({ z: 0, f: this.ringe.length % 2 }); }
      const px = cx * w, py = cy * h;
      for (const ring of this.ringe) {
        ring.z += dt * (.5 + hoeren.bass * .3);
        const rr = Math.pow(ring.z, 2.4) * h * 1.6 * this.offen, a = Math.sin(Math.min(1, ring.z) * Math.PI) * s * .7;
        const g = l.createRadialGradient(px, py, rr * .9, px, py, rr * 1.12 + 2);
        g.addColorStop(0, rgba(ring.f ? f1 : f0, 0)); g.addColorStop(.5, rgba(mische(ring.f ? f1 : f0, [255, 255, 255], .3), a)); g.addColorStop(1, rgba(ring.f ? f1 : f0, 0));
        l.fillStyle = g; l.beginPath(); l.arc(px, py, rr * 1.12 + 2, 0, Math.PI * 2); l.fill();
      }
      this.ringe = this.ringe.filter((x) => x.z < 1);
      /* Kunstnebel im Raum vor dem Tunnel, schwach in der Laserfarbe angestrahlt */
      r.globalCompositeOperation = "source-in"; r.fillStyle = rgba(mische(mische(f0, f1, .5), [255, 255, 255], .25), 1); r.fillRect(0, 0, w, h); r.globalCompositeOperation = "source-over";
      l.globalAlpha = (.16 + hoeren.bass * .1) * s; l.drawImage(rauchLage, 0, 0); l.globalAlpha = 1;
    } },

  /* ═══ Lagerfeuer: Wärme steigt in einem Feld auf und kühlt nach zwei wandernden Kühlkarten ab; die Zeit läuft
       als dritte Achse durchs Rauschen, darum wiederholt sich das Feuer nie ═══ */
  { id: "lagerfeuer", gruppe: "chill", dunst: 0, eigeneFarben: true, symbol: "fire",
    B: 120, HF: 150, feld: null, neu: null, zeit: 0, rest: 0, funken: [], licht: .6, waerme: 0,
    einrichten() {
      const B = this.B, HF = this.HF;
      this.feld = new Float32Array(B * HF); this.neu = new Float32Array(B * HF);
      this.lage = document.createElement("canvas"); this.lage.width = B; this.lage.height = HF;
      this.lg = this.lage.getContext("2d"); this.bildDaten = this.lg.createImageData(B, HF); this.pixel = new Uint32Array(this.bildDaten.data.buffer);
      /* Farbe der Flamme: unten fast weißgelb, darüber orange, oben dunkelrot, dann durchsichtig */
      this.palette = new Uint32Array(256);
      for (let i = 0; i < 256; i++) {
        const h = i / 204, r = klemme(h * 3), g = Math.pow(klemme((h - .22) * 1.75), 1.25), b = Math.pow(klemme((h - .72) * 2.2), 1.4) * .75, a = klemme((h - .05) * 3.2);
        this.palette[i] = (Math.round(a * 255) << 24) | (Math.round(b * a * 255) << 16) | (Math.round(g * a * 255) << 8) | Math.round(r * a * 255);
      }
      /* zwei Kühlkarten, senkrecht umlaufend, mit unterschiedlicher Körnung */
      this.kuehlA = kachelFeld(256, [[8, .5], [16, .35], [32, .25], [64, .12]]);
      this.kuehlB = kachelFeld(128, [[6, .5], [12, .4], [24, .2]]);
      /* Scheite: einmal gemalt, mit Glutstellen, die einzeln atmen */
    },
    schritt(t) {
      const B = this.B, HF = this.HF, f = this.feld, n = this.neu, A = this.kuehlA, K = this.kuehlB;
      const nachlegen = 1 + this.waerme * .18;
      for (let x = 0; x < B; x++) {
        const u = (x - B / 2) / (B * .27), form = Math.exp(-u * u * 1.3);
        const q = Math.min(1.25, form * (.42 + rausch3(x * .17, 3.7, t * 1.7) * .75 + rausch3(x * .045, 9.1, t * .3) * .45) * nachlegen);
        for (let y = HF - 3; y < HF; y++) f[y * B + x] = q;
      }
      const oA = Math.floor(t * 80), oB = Math.floor(t * 80 * 1.37), sx = Math.floor(rausch3(.5, 4.4, t * .05) * 200);
      for (let y = 0; y < HF - 3; y++) {
        const hoehe = 1 - y / HF;
        const wind = ((rausch3(y * .035, 1.3, t * .45) - .5) * 2.2 + (rausch3(.5, 7.7, t * .1) - .5) * 1.6) * hoehe * hoehe;
        const zeileA = ((y + oA) & 255) * 256, zeileB = ((y + oB) & 127) * 128, unten = (y + 1) * B, unten2 = (y + 2) * B;
        for (let x = 1; x < B - 1; x++) {
          let px = x - wind; if (px < 1) px = 1; if (px > B - 2) px = B - 2;
          const xi = px | 0, fr = px - xi;
          const mitte = f[unten + xi] * (1 - fr) + f[unten + xi + 1] * fr;
          const v = (mitte * 2 + f[unten + x - 1] + f[unten + x + 1] + f[unten2 + x] * 1.1) / 5.1;
          const cA = A[zeileA + ((x * 2) & 255)], cB = K[zeileB + ((x + sx) & 127)], cm = cA * .62 + cB * .38;
          const kuehl = .0035 + Math.pow(cm, 2.4) * .036;
          n[y * B + x] = v > kuehl ? v - kuehl : 0;
        }
      }
      for (let y = HF - 3; y < HF; y++) for (let x = 0; x < B; x++) n[y * B + x] = f[y * B + x];
      this.feld = n; this.neu = f;
    },
    malen(t, s, dt) {
      if (!this.feld) this.einrichten();
      this.waerme += (hoeren.bass - this.waerme) * Math.min(1, dt * .8);
      this.rest += Math.min(dt, .1);
      let schritte = 0;
      while (this.rest >= 1 / 80 && schritte < 6) { this.schritt(this.zeit); this.zeit += 1 / 80; this.rest -= 1 / 80; schritte++; }
      const B = this.B, HF = this.HF, f = this.feld, px = this.pixel, pal = this.palette;
      let masse = 0;
      /* Fuß der Flammen weich und unregelmäßig ausblenden: keine durchgehende Kante, die Glut darunter scheint durch */
      if (!this.saum) this.saum = Float32Array.from({ length: B }, (_, x) => rausch(x * .11, 5.5) * 9 + rausch(x * .37, 9.2) * 4);
      for (let y = 0; y < HF; y++) for (let x = 0; x < B; x++) {
        const i = y * B + x, v = f[i], e = v * klemme((HF - 9 - y - this.saum[x]) / 16); masse += v;
        px[i] = pal[e >= 1.25 ? 255 : (e * 204) | 0];
      }
      this.lg.putImageData(this.bildDaten, 0, 0);
      /* Licht im Raum folgt der echten Flammenmasse: so flackert es mit dem Feuer und nicht nach Uhr */
      this.licht += (masse / (B * HF) * 3.2 - this.licht) * Math.min(1, dt * 9);
      const w = ebene.width, h = ebene.height, breit = Math.min(w * .42, h * .56), hoch = breit * HF / B, x0 = w / 2 - breit / 2, y0 = h * .9 - hoch;
      const fx = w / 2, fy = h * .82, schein = l.createRadialGradient(fx, fy, 0, fx, fy, Math.max(w, h) * .8);
      schein.addColorStop(0, `rgba(255,120,30,${(.5 * this.licht * s).toFixed(3)})`); schein.addColorStop(.25, `rgba(255,80,10,${(.22 * this.licht * s).toFixed(3)})`); schein.addColorStop(1, "rgba(120,20,0,0)");
      l.fillStyle = schein; l.fillRect(0, 0, w, h);
      /* Hof um die Flammen: das Feld unscharf und größer */
      l.globalAlpha = .55 * s; l.imageSmoothingQuality = "high"; l.drawImage(this.lage, 0, 0, B, HF - 7, x0 - breit * .25, y0 - hoch * .2, breit * 1.5, hoch * 1.2); l.globalAlpha = 1;
      /* Funken: steigen mit dem Auftrieb, der Wind trägt sie, sie kühlen von Gelb nach Rot */
      const rate = 5 + this.waerme * 7 + (hoeren.pulse > .9 ? 25 : 0);
      if (Math.random() < rate * dt) this.funken.push({ x: (Math.random() - .5) * .35, y: .78 + Math.random() * .12, vy: -(.25 + Math.random() * .3), leben: 1, dauer: 1.6 + Math.random() * 2.2, k: Math.random() * 100 });
      for (const p of this.funken) {
        p.vy -= .02 * dt; p.y += p.vy * dt; p.x += (rausch3(p.k, p.y * 3, t * .6) - .5) * .5 * dt; p.leben -= dt / p.dauer;
      }
      this.funken = this.funken.filter((p) => p.leben > 0 && p.y > -.1);
      this.mass = { breit, hoch, x0, y0 };
    },
    /* Scheite einmal je Größe malen: Rinde mit Maserung und Querrissen, Ast, verkohlter Teil zum Feuer hin mit
       Kohleschollen, Stirnseite mit Jahresringen. Die Risse der Kohle gehen zusätzlich in eine Maske für die Glut */
    holzBauen(B, d) {
      const spez = [
        { x: .02, y: -.9, laenge: .74, dicke: 1, winkel: .03, innen: 0, k: 11 },
        { x: -.2, y: -.5, laenge: .62, dicke: 1.05, winkel: -.2, innen: 1, k: 23 },
        { x: .21, y: -.45, laenge: .58, dicke: .95, winkel: .22, innen: -1, k: 37 },
      ];
      this.holz = { B: Math.round(B), scheite: spez.map((p) => this.scheitBauen(p, B, d)) };
      this.holz.kohlen = Array.from({ length: 30 }, (_, i) => {
        const vorn = i < 6, r = d * (.2 + Math.random() * .25), ecken = 6 + Math.floor(Math.random() * 4);
        return { u: (Math.random() - .5) * (vorn ? .3 : .42), v: vorn ? -(.25 + Math.random() * .3) : -(.55 + Math.random() * .7), r, vorn,
          form: Array.from({ length: ecken }, () => .7 + Math.random() * .45), dreh: Math.random() * 6, asche: Math.random() < .22, k: Math.random() * 100 };
      });
    },
    scheitBauen(p, B, d) {
      const L = p.laenge * B, D = p.dicke * d, rand = 8, w = Math.ceil(L + rand * 2), h = Math.ceil(D + rand * 2);
      const neu = () => { const k = document.createElement("canvas"); k.width = w; k.height = h; const g = k.getContext("2d"); g.translate(w / 2, h / 2); return [k, g]; };
      const [holz, g] = neu(), [maske, m] = neu(), [glut] = neu();
      const koerper = (ctx) => { ctx.beginPath(); ctx.roundRect(-L / 2, -D / 2, L, D, D * .45); };
      const zufall = (() => { let x = p.k * 9301 + 49297; return () => (x = (x * 9301 + 49297) % 233280) / 233280; })();
      /* Rinde: Rundung über den Verlauf, oben heller */
      const rg = g.createLinearGradient(0, -D / 2, 0, D / 2);
      rg.addColorStop(0, "#5c3f28"); rg.addColorStop(.2, "#432c1b"); rg.addColorStop(.62, "#2a1b10"); rg.addColorStop(1, "#0d0705");
      koerper(g); g.fillStyle = rg; g.fill(); g.save(); koerper(g); g.clip();
      /* Maserung längs: dunkle Furchen, dazwischen helle Grate */
      for (let i = 0; i < L * 1.1; i++) {
        const y = (zufall() - .5) * D, x = (zufall() - .6) * L, len = 8 + zufall() * L * .2, hell = zufall() < .3;
        g.strokeStyle = hell ? `rgba(150,108,72,${(.07 + zufall() * .12).toFixed(3)})` : `rgba(8,4,2,${(.22 + zufall() * .38).toFixed(3)})`;
        g.lineWidth = hell ? .7 : .9 + zufall() * 1.7;
        g.beginPath(); g.moveTo(x, y); g.bezierCurveTo(x + len * .3, y + (zufall() - .5) * 2, x + len * .7, y + (zufall() - .5) * 2, x + len, y + (zufall() - .5) * 3); g.stroke();
      }
      for (let i = 0; i < L / 7; i++) {
        const x = (zufall() - .5) * L, y = (zufall() - .5) * D * .8;
        g.strokeStyle = "rgba(4,2,1,.55)"; g.lineWidth = .8 + zufall(); g.beginPath(); g.moveTo(x, y); g.lineTo(x + (zufall() - .5) * 4, y + D * (.06 + zufall() * .16)); g.stroke();
      }
      /* ein Ast */
      const ax = (zufall() - .5) * L * .5, ay = (zufall() - .5) * D * .3;
      g.fillStyle = "#24160c"; g.beginPath(); g.ellipse(ax, ay, D * .16, D * .11, 0, 0, Math.PI * 2); g.fill();
      g.strokeStyle = "rgba(120,85,55,.35)"; g.lineWidth = 1; g.beginPath(); g.ellipse(ax, ay, D * .1, D * .06, 0, 0, Math.PI * 2); g.stroke();
      /* Verkohlung zum Feuer hin, Rand unregelmäßig */
      const kohle = (x) => { const u = x / L + .5; return p.innen === 1 ? klemme((u - .42) / .22) : p.innen === -1 ? klemme((.58 - u) / .22) : klemme(1 - Math.abs(u - .5) / .32); };
      for (let x = -L / 2; x < L / 2; x += 2) {
        for (let y = -D / 2; y < D / 2; y += 2) {
          const a = klemme(kohle(x) * 1.25 + (rausch(x * .06 + p.k, y * .09) - .5) * .9);
          if (a > .02) { g.fillStyle = `rgba(7,5,4,${(a * .93).toFixed(3)})`; g.fillRect(x, y, 2, 2); }
        }
      }
      /* Kohleschollen: Längsrisse und Querrisse bilden Blöcke; dunkel im Holz, hell in der Glutmaske */
      m.lineCap = g.lineCap = "round"; m.filter = "blur(.8px)";
      const reihen = 5, zeilen = Array.from({ length: reihen + 1 }, (_, r) => -D / 2 + D * r / reihen + (r && r < reihen ? (zufall() - .5) * D * .08 : 0));
      const riss = (x0, y0, x1, y1, a) => {
        g.strokeStyle = "rgba(2,1,0,.9)"; g.lineWidth = 1.5; g.beginPath(); g.moveTo(x0, y0); g.lineTo(x1, y1); g.stroke();
        m.strokeStyle = `rgba(255,255,255,${a.toFixed(3)})`; m.lineWidth = 2.2; m.beginPath(); m.moveTo(x0, y0); m.lineTo(x1, y1); m.stroke();
      };
      for (let r = 1; r < reihen; r++) {
        let y = zeilen[r], x = -L / 2;
        while (x < L / 2) {
          const schritt = 3 + zufall() * 5, ny = y + (zufall() - .5) * 2.4 + (zeilen[r] - y) * .15, a = kohle(x);
          if (a > .35 && zufall() > .22) riss(x, y, x + schritt, ny, a * (.6 + zufall() * .4));
          x += schritt; y = ny;
        }
      }
      for (let r = 0; r < reihen; r++) for (let x = -L / 2 + zufall() * 10; x < L / 2; x += D * (.16 + zufall() * .3)) {
        const a = kohle(x); if (a < .45 || zufall() < .25) continue;
        const kn = x + (zufall() - .5) * 4, mitte = (zeilen[r] + zeilen[r + 1]) / 2;
        riss(x, zeilen[r], kn, mitte, a * .85); riss(kn, mitte, x + (zufall() - .5) * 5, zeilen[r + 1], a * .85);
      }
      g.restore();
      /* Stirnseite außen: helles Holz, Jahresringe, Trockenrisse, Rindenrand */
      if (p.innen !== 0) {
        const ex = -p.innen * (L / 2 - D * .16), rx = D * .17, ry = D * .47;
        const sg = g.createRadialGradient(ex, 0, 0, ex, 0, ry); sg.addColorStop(0, "#a27650"); sg.addColorStop(.7, "#7d5536"); sg.addColorStop(1, "#4a301c");
        g.fillStyle = sg; g.beginPath(); g.ellipse(ex, 0, rx, ry, 0, 0, Math.PI * 2); g.fill();
        g.strokeStyle = "rgba(70,40,20,.45)"; g.lineWidth = .8;
        for (let k = .14; k < .95; k += .09 + zufall() * .05) { g.beginPath(); g.ellipse(ex, 0, rx * k, ry * k, 0, 0, Math.PI * 2); g.stroke(); }
        g.strokeStyle = "rgba(30,15,6,.7)"; g.lineWidth = 1;
        for (let k = 0; k < 3; k++) { const a = zufall() * Math.PI * 2; g.beginPath(); g.moveTo(ex + Math.cos(a) * rx * .1, Math.sin(a) * ry * .1); g.lineTo(ex + Math.cos(a) * rx * .8, Math.sin(a) * ry * .8); g.stroke(); }
        g.strokeStyle = "#1a0f07"; g.lineWidth = D * .07; g.beginPath(); g.ellipse(ex, 0, rx, ry, 0, 0, Math.PI * 2); g.stroke();
      }
      return { ...p, L, D, w, h, holz, maske, glut, x: p.x * B, y: p.y * d };
    },
    scheitZeigen(sch, mx, boden, t, licht) {
      const a0 = c.globalAlpha;
      c.save(); c.translate(mx + sch.x, boden + sch.y); c.rotate(sch.winkel);
      c.drawImage(sch.holz, -sch.w / 2, -sch.h / 2);
      /* Feuerschein auf der Oberseite, flackert mit dem Feuer */
      c.save(); c.beginPath(); c.roundRect(-sch.L / 2, -sch.D / 2, sch.L, sch.D, sch.D * .45); c.clip(); c.globalCompositeOperation = "lighter";
      const rg = c.createLinearGradient(0, -sch.D / 2, 0, sch.D * .15);
      rg.addColorStop(0, `rgba(255,120,40,${klemme(.3 * licht).toFixed(3)})`); rg.addColorStop(1, "rgba(255,80,20,0)");
      c.fillStyle = rg; c.fillRect(-sch.L / 2, -sch.D / 2, sch.L, sch.D); c.restore();
      /* Glut in den Rissen: langsam wandernde Glutwolken, sichtbar nur in der Rissmaske; dazu ein weicher Hof */
      const g = sch.glut.getContext("2d"); g.setTransform(1, 0, 0, 1, 0, 0); g.globalCompositeOperation = "source-over"; g.clearRect(0, 0, sch.w, sch.h);
      musterFlaeche(g, GLUT, t * 4 + sch.k * 7, t * 1.7, sch.w * .7, 1, sch.w, sch.h);
      g.globalCompositeOperation = "destination-in"; g.drawImage(sch.maske, 0, 0);
      c.globalCompositeOperation = "lighter"; c.globalAlpha = a0 * klemme(.35 + licht);
      c.drawImage(sch.glut, -sch.w / 2, -sch.h / 2);
      c.filter = "blur(4px)"; c.drawImage(sch.glut, -sch.w / 2, -sch.h / 2); c.filter = "none";
      c.restore(); c.globalAlpha = a0; c.globalCompositeOperation = "source-over";
    },
    /* Glutbett: Kohlestücke, jedes glimmt für sich, manche mit weißer Asche */
    glutbett(mx, boden, B, d, t, licht, vorn) {
      for (const k of this.holz.kohlen) {
        if (k.vorn !== vorn) continue;
        const x = mx + k.u * B, y = boden + k.v * d + d * .15;
        c.save(); c.translate(x, y); c.rotate(k.dreh);
        c.beginPath(); k.form.forEach((f, i) => { const a = i / k.form.length * Math.PI * 2, px = Math.cos(a) * k.r * f, py = Math.sin(a) * k.r * f * .7; i ? c.lineTo(px, py) : c.moveTo(px, py); }); c.closePath();
        c.fillStyle = k.asche ? "#2e2a27" : "#120b07"; c.fill();
        const glimm = Math.pow(rausch3(k.k, 0, t * .3), 1.6) * klemme(.4 + licht) * (k.asche ? .55 : 1.15);
        c.save(); c.clip(); c.globalCompositeOperation = "lighter";
        const gr = c.createRadialGradient(0, k.r * .15, 0, 0, 0, k.r * 1.05);
        gr.addColorStop(0, `rgba(255,${Math.round(110 + 100 * glimm)},${Math.round(35 * glimm)},${klemme(glimm).toFixed(3)})`);
        gr.addColorStop(.6, `rgba(210,45,8,${klemme(glimm * .75).toFixed(3)})`); gr.addColorStop(1, "rgba(110,10,0,0)");
        c.fillStyle = gr; c.fillRect(-k.r * 1.5, -k.r * 1.5, k.r * 3, k.r * 3); c.restore();
        if (k.asche) { c.fillStyle = "rgba(190,184,176,.2)"; c.beginPath(); c.ellipse(0, -k.r * .22, k.r * .62, k.r * .24, 0, 0, Math.PI * 2); c.fill(); }
        c.restore();
      }
    },
    scharf(t, s) {
      if (!this.mass) return;
      const k = 1 / LS, { breit, hoch, x0, y0 } = this.mass, B = breit * k, Hh = hoch * k, X = x0 * k, Y = y0 * k, mx = W / 2, boden = Y + Hh * (this.HF - 7) / this.HF + B * .03;
      /* Boden, warm angestrahlt */
      const bg = c.createRadialGradient(mx, boden, 0, mx, boden, B * 1.1);
      bg.addColorStop(0, `rgba(255,110,30,${(.32 * this.licht * s).toFixed(3)})`); bg.addColorStop(1, "rgba(80,20,0,0)");
      c.save(); c.translate(mx, boden); c.scale(1, .22); c.translate(-mx, -boden); c.fillStyle = bg; c.beginPath(); c.arc(mx, boden, B * 1.1, 0, Math.PI * 2); c.fill(); c.restore();
      /* Glutbett hinten, dann die Scheite mit Rinde, Kohle und Glut in den Rissen, dann Glut vorn */
      const d = B * .075;
      if (!this.holz || this.holz.B !== Math.round(B)) this.holzBauen(B, d);
      const lichtJetzt = this.licht * s;
      this.glutbett(mx, boden, B, d, t, lichtJetzt, false);
      for (const sch of this.holz.scheite) this.scheitZeigen(sch, mx, boden, t, lichtJetzt);
      this.glutbett(mx, boden, B, d, t, lichtJetzt, true);
      c.globalCompositeOperation = "lighter";
      /* Flammen über den Scheiten */
      /* die drei Quellzeilen ganz unten bleiben unsichtbar, die Flammen beginnen hinter den Scheiten */
      c.imageSmoothingEnabled = true; c.imageSmoothingQuality = "high"; c.drawImage(this.lage, 0, 0, this.B, this.HF - 7, X, Y, B, Hh * (this.HF - 7) / this.HF);
      for (const p of this.funken) {
        const fx = mx + p.x * B, fy = Y + p.y * Hh, heiss = p.leben, farbe = heiss > .6 ? "255,200,90" : heiss > .3 ? "255,120,30" : "200,40,10";
        c.fillStyle = `rgba(${farbe},${klemme(heiss * 1.3 * s).toFixed(3)})`; c.beginPath(); c.arc(fx, fy, 1.1 + heiss * .9, 0, Math.PI * 2); c.fill();
      }
      c.globalCompositeOperation = "source-over";
    } },

  /* ═══ Lavalampen: Wachs als weiches Feld aus Kugeln; unten heizt die Glühlampe, oben kühlt das Wachs und sinkt.
       Licht kommt von unten durch Flüssigkeit und Wachs, das Glas hat Kanten und Spiegelungen. Ringsum eine
       warmweiße Lichterkette, die ruhig wie ein Umgebungslicht in die Fläche strahlt ═══ */
  { id: "lavalampen", gruppe: "chill", dunst: .2, symbol: "flask",
    lampen: null, GB: 84, GH: 220, kette: null,
    /* feste Farbe je Lampe: Lavalampen wechseln nicht im Takt */
    farbeFest(i) { const f = farben(); return f[i % f.length]; },
    einrichten() {
      this.lampen = [[.27, .84, 0], [.5, 1.04, 1], [.73, .8, 2]].map(([x, groesse, fi]) => {
        const lage = document.createElement("canvas"); lage.width = this.GB; lage.height = this.GH; const g = lage.getContext("2d"), bildDaten = g.createImageData(this.GB, this.GH);
        const kugeln = Array.from({ length: 7 }, (_, i) => ({ x: .5 + (Math.random() - .5) * .2, y: .25 + Math.random() * .65, r: .05 + Math.random() * .055, w: Math.random(), vy: 0, k: Math.random() * 100 + i }));
        return { x, groesse, fi, lage, g, bildDaten, kugeln, glanz: .7 };
      });
    },
    /* halbe Glasbreite je Höhe (0 oben, 1 unten): oben schmal, unten breit, am Boden leicht eingezogen */
    halbbreite(v) { return (.24 + .22 * v) * (v > .93 ? 1 - Math.pow((v - .93) / .07, 2) * .1 : 1) * (v < .05 ? .75 + .25 * v / .05 : 1); },
    malen(t, s, dt) {
      if (!this.lampen) this.einrichten();
      const w = ebene.width, h = ebene.height, GB = this.GB, GH = this.GH;
      for (const lampe of this.lampen) {
        for (const b of lampe.kugeln) {
          if (b.y > .84) b.w += dt * .085 * (1 + hoeren.bass * .2); else if (b.y < .2) b.w -= dt * .1; else b.w -= dt * .011;
          b.w = klemme(b.w);
          b.vy += -(b.w - .5) * dt * .04; b.vy *= Math.exp(-dt * .85); b.y += b.vy * dt;
          if (b.y < .09) { b.y = .09; b.vy = Math.abs(b.vy) * .2; } if (b.y > .96) { b.y = .96; b.vy = -Math.abs(b.vy) * .2; }
          const grenze = this.halbbreite(b.y) - b.r * .4;
          b.x = .5 + Math.max(-grenze, Math.min(grenze, b.x - .5 + (rausch3(b.k, 0, t * .07) - .5) * dt * .03));
        }
        const d = lampe.bildDaten.data, wachs = this.farbeFest(lampe.fi), fluessig = mische(this.farbeFest(lampe.fi + 2), [14, 10, 22], .62), seitlich = .42;
        for (let gy = 0; gy < GH; gy++) {
          const v = (gy + .5) / GH, hb = this.halbbreite(v), unten = Math.pow(v, 1.6), birne = Math.exp(-Math.pow((1 - v) / .12, 2));
          for (let gx = 0; gx < GB; gx++) {
            const u = (gx + .5) / GB - .5, i = (gy * GB + gx) * 4, q = Math.abs(u) / hb;
            const deckung = klemme((hb - Math.abs(u)) * GB + .5);   /* Kantenglättung: Anteil des Bildpunkts im Glas */
            if (deckung <= 0) { d[i + 3] = 0; continue; }
            /* Feld: Wachssee am Boden plus Kugeln; schnelle Kugeln ziehen sich senkrecht in die Länge */
            let feld = Math.max(0, (v - .91) * 20);
            for (const b of lampe.kugeln) { const dx = (u + .5 - b.x) * seitlich, dy = (v - b.y) / (1 + Math.abs(b.vy) * 18); feld += b.r * b.r * .17 / (dx * dx + dy * dy + 1e-4); }
            const innen = sanft(klemme((feld - .88) / .24)), dicke = klemme((feld - 1) * .7), zyl = 1 - q * q;
            const licht = .3 + .7 * unten + birne * .6;
            for (let k = 0; k < 3; k++) {
              /* Flüssigkeit: von unten durchleuchtet, zur Mitte heller; Wachs: am Rand satt und dunkler, innen hell */
              const fl = fluessig[k] * (.35 + .9 * licht) * (.55 + .45 * zyl) + birne * 70;
              const wx = wachs[k] * (.45 + .75 * licht) * (.7 + .3 * dicke) + 90 * dicke * licht + 40 * birne;
              let wert = fl * (1 - innen) + wx * innen;
              wert *= 1 - Math.pow(q, 10) * .45;                                       /* Glaskante dunkler */
              wert += 255 * (Math.exp(-Math.pow((u / hb + .58) / .05, 2)) * .32 + Math.exp(-Math.pow((u / hb - .72) / .04, 2)) * .1) * (.6 + .4 * (1 - v));   /* Spiegelungen */
              d[i + k] = wert > 255 ? 255 : wert;
            }
            d[i + 3] = 255 * deckung;
          }
        }
        lampe.g.putImageData(lampe.bildDaten, 0, 0);
        const hoch = h * .46 * lampe.groesse, lx = w * lampe.x, ly = h * .9 - hoch * .45;
        lampe.glanz += ((.8 + hoeren.mitte * .06) - lampe.glanz) * Math.min(1, dt * .25);   /* langsam, ohne Schlag */
        const g = l.createRadialGradient(lx, ly, 0, lx, ly, hoch * 1.35);
        g.addColorStop(0, rgba(wachs, .4 * lampe.glanz * s)); g.addColorStop(.4, rgba(wachs, .12 * lampe.glanz * s)); g.addColorStop(1, rgba(wachs, 0));
        l.fillStyle = g; l.beginPath(); l.arc(lx, ly, hoch * 1.35, 0, Math.PI * 2); l.fill();
      }
      /* Umgebungslicht der Lichterkette am Rand */
      if (this.kette) for (const [x, y, f, a] of this.kette) {
        const r = Math.min(w, h) * .035, gx = x * LS, gy = y * LS, g = l.createRadialGradient(gx, gy, 0, gx, gy, r);
        g.addColorStop(0, rgba(f, .16 * a * s)); g.addColorStop(1, rgba(f, 0)); l.fillStyle = g; l.beginPath(); l.arc(gx, gy, r, 0, Math.PI * 2); l.fill();
      }
    },
    /* Lichterkette: Draht mit Durchhang zwischen Haken, Birnchen in Abständen, warmweiß und gleichmäßig */
    ketteZeichnen(t, s) {
      const rand = 16, haken = 230, abstand = 42, durchhang = 14, punkte = [];
      const strecke = (x0, y0, x1, y1, nx, ny) => {
        const laenge = Math.hypot(x1 - x0, y1 - y0), felder = Math.max(1, Math.round(laenge / haken));
        const ort = (p) => { const f = (p * felder) % 1, bogen = Math.sin(Math.PI * f) * durchhang; return [x0 + (x1 - x0) * p + nx * bogen, y0 + (y1 - y0) * p + ny * bogen]; };
        c.beginPath(); for (let i = 0; i <= 80; i++) { const [x, y] = ort(i / 80); i ? c.lineTo(x, y) : c.moveTo(x, y); } c.stroke();
        for (let p = abstand / 2 / laenge; p < 1; p += abstand / laenge) punkte.push(ort(p));
      };
      c.strokeStyle = "rgba(25,28,22,.9)"; c.lineWidth = 1.4;
      strecke(rand, rand, W - rand, rand, 0, 1); strecke(W - rand, rand, W - rand, H - rand, -1, 0);
      strecke(W - rand, H - rand, rand, H - rand, 0, -1); strecke(rand, H - rand, rand, rand, 1, 0);
      /* warmweiß und ruhig: kein Flackern, keine Farbwechsel */
      const farbeHier = [255, 196, 120], an = .9; this.kette = [];
      punkte.forEach(([x, y]) => {
        this.kette.push([x, y, farbeHier, an]);
        c.fillStyle = "#1c1f18"; c.fillRect(x - 2, y - 5, 4, 4);
        const g = c.createRadialGradient(x, y + 2, 0, x, y + 2, 6);
        g.addColorStop(0, rgba(mische(farbeHier, [255, 255, 255], .55), an * s)); g.addColorStop(.35, rgba(farbeHier, .8 * an * s)); g.addColorStop(1, rgba(farbeHier, 0));
        c.globalCompositeOperation = "lighter"; c.fillStyle = g; c.beginPath(); c.arc(x, y + 2, 6, 0, Math.PI * 2); c.fill(); c.globalCompositeOperation = "source-over";
      });
    },
    /* Chromkörper mit gewölbtem Umriss: Spiegelstreifen quer, Farbe der Lampe gespiegelt, Bürstenschliff, unten dunkler */
    chrom(x, yOben, yUnten, wOben, wUnten, krumm, wachs, s, oben) {
      const neig = .17, prof = (t) => wOben + (wUnten - wOben) * Math.pow(t, krumm);
      c.save(); c.beginPath();
      for (let i = 0; i <= 24; i++) { const t = i / 24; c.lineTo(x - prof(t), yOben + (yUnten - yOben) * t); }
      c.ellipse(x, yUnten, wUnten, wUnten * neig, 0, Math.PI, 0, false);
      for (let i = 24; i >= 0; i--) { const t = i / 24; c.lineTo(x + prof(t), yOben + (yUnten - yOben) * t); }
      c.ellipse(x, yOben, wOben, wOben * neig, 0, 0, Math.PI, oben);
      c.closePath(); c.clip();
      const b = Math.max(wOben, wUnten), g = c.createLinearGradient(x - b, 0, x + b, 0);
      [[0, "#08090b"], [.07, "#25282d"], [.19, "#8d949e"], [.26, "#eef1f5"], [.32, "#a3aab3"], [.46, "#3a3e45"], [.6, "#191b1f"], [.76, "#5b616a"], [.85, "#aeb5be"], [.92, "#3a3e44"], [1, "#08090b"]].forEach(([p, f]) => g.addColorStop(p, f));
      c.fillStyle = g; c.fillRect(x - b, yOben - b, b * 2, yUnten - yOben + b * 2);
      if (!this.schliff) this.schliff = kachelTextur(128, [[64, .6], [128, .4]], (v) => [255, 255, 255, klemme((v - .45) * 3) * 255]);
      const m = c.createPattern(this.schliff, "repeat"); m.setTransform(new DOMMatrix().scaleSelf(.25, 6));
      c.globalAlpha = .07; c.fillStyle = m; c.fillRect(x - b, yOben - b, b * 2, yUnten - yOben + b * 2); c.globalAlpha = 1;
      c.globalCompositeOperation = "lighter";
      const r = c.createLinearGradient(0, yOben, 0, yOben + (yUnten - yOben) * .7); r.addColorStop(0, rgba(wachs, .38 * s)); r.addColorStop(1, rgba(wachs, 0));
      c.fillStyle = r; c.fillRect(x - b, yOben - b, b * 2, yUnten - yOben + b);
      c.globalCompositeOperation = "source-over";
      const d = c.createLinearGradient(0, yOben + (yUnten - yOben) * .55, 0, yUnten + wUnten * neig); d.addColorStop(0, "rgba(0,0,0,0)"); d.addColorStop(1, "rgba(0,0,0,.45)");
      c.fillStyle = d; c.fillRect(x - b, yOben, b * 2, yUnten - yOben + b);
      c.restore();
      c.strokeStyle = "rgba(255,255,255,.45)"; c.lineWidth = 1; c.beginPath(); c.ellipse(x, yOben, wOben, wOben * neig, 0, .15, Math.PI - .15); c.stroke();
    },
    scharf(t, s) {
      if (!this.lampen) return;
      for (const lampe of this.lampen) {
        const hoch = H * .46 * lampe.groesse, glas = hoch * .64, breit = glas * this.GB / this.GH * 1.25, x = W * lampe.x, boden = H * .9;
        const fuss = hoch * .24, kappe = hoch * .11, gy = boden - fuss - glas, wachs = this.farbeFest(lampe.fi);
        /* Schein und Kontaktschatten auf dem Boden */
        const bg = c.createRadialGradient(x, boden, 0, x, boden, breit * 1.9); bg.addColorStop(0, rgba(wachs, .24 * s)); bg.addColorStop(1, rgba(wachs, 0));
        c.save(); c.translate(x, boden); c.scale(1, .18); c.translate(-x, -boden); c.fillStyle = bg; c.beginPath(); c.arc(x, boden, breit * 1.9, 0, Math.PI * 2); c.fill();
        const sg = c.createRadialGradient(x, boden, breit * .3, x, boden, breit * .85); sg.addColorStop(0, "rgba(0,0,0,.7)"); sg.addColorStop(1, "rgba(0,0,0,0)");
        c.fillStyle = sg; c.beginPath(); c.arc(x, boden, breit * .85, 0, Math.PI * 2); c.fill(); c.restore();
        const wO = breit * .43, wU = breit * .66;
        /* Glas mit Lichtkanten links und rechts */
        c.imageSmoothingEnabled = true; c.imageSmoothingQuality = "high"; c.drawImage(lampe.lage, x - breit / 2, gy, breit, glas + breit * .08);   /* reicht bis unter den gerundeten Rand des Fußes */
        for (const [seite, a] of [[-1, .3], [1, .13]]) {
          c.strokeStyle = `rgba(255,255,255,${a})`; c.lineWidth = 1.3; c.beginPath();
          for (let i = 1; i < 40; i++) { const v = i / 40; c.lineTo(x + seite * (this.halbbreite(v) * breit - 1.5), gy + v * glas); }
          c.stroke();
        }
        /* Fuß: gewölbter Chromkegel */
        this.chrom(x, boden - fuss, boden, wO, wU, 1.7, wachs, s, false);
        /* Lüftungslöcher rund um den Fuß, die Glühlampe scheint warm hindurch */
        const yl = boden - fuss * .42, wl = wO + (wU - wO) * Math.pow(.58, 1.7);
        for (let i = -3; i <= 3; i++) {
          const th = i * .32, cx = x + Math.sin(th) * wl, sx = Math.cos(th);
          c.fillStyle = "rgba(0,0,0,.75)"; c.beginPath(); c.ellipse(cx, yl, breit * .03 * sx + .5, fuss * .15, 0, 0, Math.PI * 2); c.fill();
          const lg = c.createRadialGradient(cx, yl, 0, cx, yl, fuss * .13);
          lg.addColorStop(0, `rgba(255,214,150,${(.95 * s * sx).toFixed(3)})`); lg.addColorStop(1, "rgba(255,140,40,0)");
          c.globalCompositeOperation = "lighter"; c.fillStyle = lg; c.beginPath(); c.ellipse(cx, yl, breit * .022 * sx + .4, fuss * .11, 0, 0, Math.PI * 2); c.fill(); c.globalCompositeOperation = "source-over";
        }
        /* Kappe: kleiner Chromkegel mit runder Oberseite, darunter ein dunkler Kragen */
        this.chrom(x, gy - kappe, gy + 3, breit * .14, breit * .27, .8, wachs, s, true);
      }
      this.ketteZeichnen(t, s);
    } },

  /* ═══ Polarlicht: Vorhänge aus Licht, die Strahlen laufen langsam an der Kante entlang ═══ */
  { id: "polarlicht", gruppe: "chill", dunst: 0, eigeneFarben: true, symbol: "wand-magic-sparkles",
    AB: 240, AH: 120, lage: null, sterne: null, glanz: .7,
    /* Nachthimmel als Grund: deckt die Seite, zum Horizont etwas heller */
    grund() { const g = c.createLinearGradient(0, 0, 0, H); g.addColorStop(0, "rgba(2,3,8,.96)"); g.addColorStop(.75, "rgba(6,10,20,.96)"); g.addColorStop(1, "rgba(8,12,22,.96)"); c.fillStyle = g; c.fillRect(0, 0, W, H); },
    malen(t, s, dt) {
      const AB = this.AB, AH = this.AH;
      if (!this.lage) { this.lage = document.createElement("canvas"); this.lage.width = AB; this.lage.height = AH; this.lg = this.lage.getContext("2d"); this.bildDaten = this.lg.createImageData(AB, AH); }
      this.glanz += ((.65 + hoeren.mitte * .35) - this.glanz) * Math.min(1, dt * .8);
      const d = this.bildDaten.data; d.fill(0);
      const vorhaenge = [[.42, .9, 0], [.3, .6, 1], [.52, .45, 2]];
      for (const [basis, staerke, k] of vorhaenge) {
        for (let x = 0; x < AB; x++) {
          const u = x / AB, kante = basis + (fbm(u * 2.2 + k * 9, k * 3, t * .045, 3) - .5) * .5;
          const strahl = Math.pow(rausch3(u * 70 + k * 40, k, t * .32), 2) * .7 + .3, hell = Math.pow(fbm(u * 3 + k * 5, 2 + k, t * .06, 2), 1.6) * 2.2 * staerke;
          const hoehe = .18 + .2 * rausch3(u * 4 + k, 5, t * .05);
          for (let y = 0; y < AH; y++) {
            const v = y / AH, dd = kante - v;
            const profil = dd < 0 ? Math.exp(dd * 35) : Math.exp(-dd / hoehe);
            const a = profil * strahl * hell; if (a < .004) continue;
            const oben = klemme(dd / (hoehe * 1.6)), i = (y * AB + x) * 4;
            d[i] += (60 + 140 * oben) * a; d[i + 1] += (255 - 200 * oben) * a; d[i + 2] += (140 + 90 * oben) * a; d[i + 3] = 255;
          }
        }
      }
      this.lg.putImageData(this.bildDaten, 0, 0);
      const w = ebene.width, h = ebene.height;
      l.globalAlpha = this.glanz * s; l.imageSmoothingQuality = "high"; l.drawImage(this.lage, 0, 0, w, h * .9); l.globalAlpha = 1;
    },
    scharf(t, s) {
      if (!this.sterne) this.sterne = Array.from({ length: 260 }, () => [Math.random(), Math.pow(Math.random(), 1.4) * .8, Math.random() * 100, .4 + Math.random() * .9]);
      for (const [u, v, k, gr] of this.sterne) {
        const a = (.25 + .5 * rausch3(k, 0, t * 1.5)) * s;
        c.fillStyle = `rgba(225,235,255,${a.toFixed(3)})`; c.fillRect(u * W, v * H, gr, gr);
      }
      /* Bergkamm als Scherenschnitt */
      c.fillStyle = "#030406"; c.beginPath(); c.moveTo(0, H);
      for (let x = 0; x <= W; x += 4) c.lineTo(x, H * (.9 - .22 * Math.pow(rausch(x / W * 2.2 + 3, 8), 1.6) - .07 * fbm(x / W * 9, 1.5, 0, 4)));
      c.lineTo(W, H); c.closePath(); c.fill();
    } },

  /* ═══ Wasserlicht: Lichtnetz wie vom Grund eines Beckens an die Decke geworfen ═══ */
  { id: "wasserlicht", gruppe: "chill", dunst: .2, symbol: "water",
    WB: 128, WH: 72, lage: null, zeit: 0, glanz: .7,
    malen(t, s, dt) {
      const WB = this.WB, WH = this.WH;
      if (!this.lage) { this.lage = document.createElement("canvas"); this.lage.width = WB; this.lage.height = WH; this.lg = this.lage.getContext("2d"); this.bildDaten = this.lg.createImageData(WB, WH); }
      this.zeit += dt * (.32 + hoeren.bass * .12);
      this.glanz += ((.6 + hoeren.mitte * .4) - this.glanz) * Math.min(1, dt * 2);
      const d = this.bildDaten.data, f = mische(farbe(1), [110, 225, 255], .78), z = this.zeit + 23;
      for (let gy = 0; gy < WH; gy++) for (let gx = 0; gx < WB; gx++) {
        const px = gx / WB * 6.2831 - 250, py = gy / WB * 6.2831 - 250;
        let ix = px, iy = py, cc = 1;
        for (let n = 0; n < 4; n++) {
          const tt = z * (1 - 3.5 / (n + 1)), nx = px + Math.cos(tt - ix) + Math.sin(tt + iy), ny = py + Math.sin(tt - iy) + Math.cos(tt + ix);
          ix = nx; iy = ny; cc += 1 / Math.hypot(px / (Math.sin(ix + tt) / .005), py / (Math.cos(iy + tt) / .005));
        }
        cc /= 4; cc = 1.17 - Math.pow(cc, 1.4); const wert = Math.min(1, Math.pow(Math.abs(cc), 8));
        const i = (gy * WB + gx) * 4; d[i] = f[0] * wert; d[i + 1] = f[1] * wert; d[i + 2] = f[2] * wert; d[i + 3] = 255;
      }
      this.lg.putImageData(this.bildDaten, 0, 0);
      const w = ebene.width, h = ebene.height;
      l.globalAlpha = this.glanz * s; l.imageSmoothingQuality = "high"; l.drawImage(this.lage, 0, 0, w, h); l.drawImage(this.lage, 0, 0, w, h); l.globalAlpha = 1;
    } },

  /* ═══ Sternenhimmel: der Himmel dreht sich gleichmäßig um den Pol, Sternschnuppen kommen selten ═══ */
  { id: "sternenhimmel", gruppe: "chill", dunst: 0, eigeneFarben: true, symbol: "meteor",
    sterne: null, dreh: 0, schnuppen: [],
    /* Nachthimmel als Grund: deckt die Seite, zum Horizont etwas heller */
    grund() { const g = c.createLinearGradient(0, 0, 0, H); g.addColorStop(0, "rgba(2,3,8,.96)"); g.addColorStop(.75, "rgba(6,10,20,.96)"); g.addColorStop(1, "rgba(8,12,22,.96)"); c.fillStyle = g; c.fillRect(0, 0, W, H); },
    malen(t, s, dt) {
      const w = ebene.width, h = ebene.height;
      /* nur die Drehung des Himmels; die Sterne malt die scharfe Ebene */
      this.dreh += dt * .012;
    },
    scharf(t, s, dt) {
      if (!this.sterne) this.sterne = Array.from({ length: 3200 }, () => { const r = Math.sqrt(.04 + Math.random() * .96) * 1.05, a = Math.random() * Math.PI * 2, f = Math.random(); return [r, a, Math.random() * 100, .5 + Math.pow(Math.random(), 4) * 2.2, f < .15 ? [255, 220, 180] : f < .3 ? [190, 210, 255] : [235, 240, 255]]; });
      const px = W * .5, py = -H * .4, R = Math.hypot(W, H);
      for (const [r, a, k, gr, f] of this.sterne) {
        const x = px + Math.cos(a + this.dreh) * r * R, y = py + Math.sin(a + this.dreh) * r * R;
        if (x < -4 || x > W + 4 || y < -4 || y > H + 4) continue;
        const funkeln = (.45 + .55 * Math.pow(rausch3(k, 0, t * (1.5 + hoeren.hoehe)), 1.5)) * s;
        c.fillStyle = rgba(f, funkeln); c.beginPath(); c.arc(x, y, gr * .6, 0, Math.PI * 2); c.fill();
        if (gr > 1.8) { const g = c.createRadialGradient(x, y, 0, x, y, gr * 3); g.addColorStop(0, rgba(f, .25 * funkeln)); g.addColorStop(1, rgba(f, 0)); c.fillStyle = g; c.beginPath(); c.arc(x, y, gr * 3, 0, Math.PI * 2); c.fill(); }
      }
      if (Math.random() < (.12 + (hoeren.pulse > .9 ? .5 : 0)) * (dt || .016)) this.schnuppen.push({ x: Math.random() * W, y: Math.random() * H * .4, a: .35 + Math.random() * .5, v: W * (.6 + Math.random() * .5), leben: 1 });
      c.lineCap = "round";
      for (const p of this.schnuppen) {
        p.leben -= (dt || .016) * 1.4; p.x += Math.cos(p.a) * p.v * (dt || .016); p.y += Math.sin(p.a) * p.v * (dt || .016);
        const lx = p.x - Math.cos(p.a) * W * .12, ly = p.y - Math.sin(p.a) * W * .12, g = c.createLinearGradient(lx, ly, p.x, p.y);
        g.addColorStop(0, "rgba(255,255,255,0)"); g.addColorStop(1, `rgba(255,255,255,${(Math.sin(p.leben * Math.PI) * .9 * s).toFixed(3)})`);
        c.strokeStyle = g; c.lineWidth = 1.6; c.beginPath(); c.moveTo(lx, ly); c.lineTo(p.x, p.y); c.stroke();
      }
      this.schnuppen = this.schnuppen.filter((p) => p.leben > 0);
    } },
];

/* ═══════════ Auftakt: großes Logo mit Tiefe, bevor der Effekt-Modus oder ein Video beginnt ═══════════
   Die Schrift wird einmal je Breite in Lagen gemalt (Vorderseite, Flanke, Glanzlage). Die Flanke wird in vielen
   Schichten versetzt gestapelt; dreht das Logo, wandert die Flanke mit: so wirkt es räumlich */
const AUFTAKT_DAUER = 6.2;
const auftakt = {
  start: null, wunsch: false, lagen: null, breiteBei: 0, halten: false,
  starten() { this.halten = false; this.wunsch = true; },
  /* Abspann: dasselbe Logo kommt herein und bleibt stehen, darunter der Urheber */
  abspann() { this.halten = true; this.wunsch = true; },
  bauen() {
    if (!document.fonts.check('700 40px "Chakra Petch"')) { document.fonts.load('700 40px "Chakra Petch"'); return false; }
    /* Größe: so groß wie möglich, das ganze Logo höchstens 84 % der Breite */
    const m = document.createElement("canvas").getContext("2d"), messen = (g) => { m.font = `700 ${g}px "Chakra Petch"`; const r = m.measureText("RadioHub").width; m.font = `700 ${Math.round(g * .5)}px "Chakra Petch"`; return [r, m.measureText("PRO").width]; };
    let fs = Math.round(Math.min(W * .13, H * .27)), [bR, bP] = messen(fs);
    const passt = W * .84 / (bR + bP + fs * .28); if (passt < 1) { fs = Math.floor(fs * passt); [bR, bP] = messen(fs); }
    const pro = Math.round(fs * .5);
    const luft = fs * .08, rand = fs * .1, breit = Math.ceil(bR + luft + bP + rand * 2), hoch = Math.ceil(fs * 1.2), linie = fs * .95;
    const lage = () => { const k = document.createElement("canvas"); k.width = breit; k.height = hoch; return [k, k.getContext("2d")]; };
    const schreiben = (g, fa, fb) => {
      g.font = `700 ${fs}px "Chakra Petch"`; g.fillStyle = fa; g.fillText("RadioHub", rand, linie);
      g.font = `700 ${pro}px "Chakra Petch"`; g.fillStyle = fb; g.fillText("PRO", rand + bR + luft, linie - fs * .34);
    };
    const [front, gf] = lage(), [flanke, gs] = lage(), [glanz] = lage();
    const silber = gf.createLinearGradient(0, linie - fs * .72, 0, linie);
    silber.addColorStop(0, "#ffffff"); silber.addColorStop(.42, "#cfd7e2"); silber.addColorStop(.5, "#8a96a8"); silber.addColorStop(.75, "#b9c3d1"); silber.addColorStop(1, "#eef2f7");
    const gold = gf.createLinearGradient(0, linie - fs * .7, 0, linie - fs * .34);
    gold.addColorStop(0, "#ffe6a8"); gold.addColorStop(.5, "#ff9900"); gold.addColorStop(1, "#c45f00");
    schreiben(gf, silber, gold);
    gf.globalCompositeOperation = "source-atop"; gf.strokeStyle = "rgba(255,255,255,.35)"; gf.lineWidth = Math.max(1, fs / 90);
    gf.font = `700 ${fs}px "Chakra Petch"`; gf.strokeText("RadioHub", rand, linie - 1);
    schreiben(gs, "#0b1018", "#2e1600");
    const [kante, gk] = lage(); schreiben(gk, "#56637a", "#a85a00");
    this.lagen = { front, flanke, kante, glanz, breit, hoch, fs }; this.breiteBei = W;
  },
  /* Ablauf wie ein Filmvorspann: Kinobalken, Logo kommt aus dem Dunkel ins Licht, Strahlen und Staub dahinter,
     Glanz über die Schrift mit breitem Objektivstreifen, Unterzeile läuft auf, am Ende ein warmes Aufleuchten */
  zeichnen(t) {
    if (this.wunsch) {
      this.start = t; this.wunsch = false;
      /* Kinoklang dazu, wenn Musik läuft (die Aufnahme setzt ihn selbst in den vorab berechneten Klang) */
      if (klang.laeuft) klang.vorspann(AUFTAKT_DAUER);
    }
    if (this.start === null || (!this.halten && t - this.start >= AUFTAKT_DAUER)) return;
    if ((!this.lagen || this.breiteBei !== W) && this.bauen() === false) return;
    const D = AUFTAKT_DAUER, z = this.halten ? Math.min(t - this.start, 4.3) : t - this.start;
    const ein = sanft(klemme((z - .3) / 1.7)), aus = 1 - sanft(klemme((z - (D - 1)) / 1)), licht = sanft(klemme((z - .6) / 1.7)), nah = sanft(klemme((z - (D - 1.2)) / 1.2));
    const { front, flanke, kante, glanz, breit, hoch, fs } = this.lagen, cx = W / 2, cy = H * (this.halten ? .36 : .45);
    c.save(); c.setTransform(DPR, 0, 0, DPR, 0, 0); c.globalAlpha = 1; c.globalCompositeOperation = "source-over";
    const dunkel = sanft(klemme(z / .9));   /* die App verschwindet weich hinter der Bühne */
    c.fillStyle = `rgba(2,3,6,${(.98 * aus * dunkel).toFixed(3)})`; c.fillRect(0, 0, W, H);
    c.globalCompositeOperation = "lighter";
    /* Lichtstrahlen hinter dem Logo, am kräftigsten, wenn der Glanz läuft */
    if (!this.strahlen) this.strahlen = Array.from({ length: 64 }, () => [Math.random() * Math.PI * 2, .35 + Math.random() * .65, .004 + Math.random() * .014, Math.random()]);
    const kraft = (.3 + .7 * klemme(1 - Math.abs(z - 2.9) / 1.7)) * ein * aus;
    for (const [a0, lang, br, k] of this.strahlen) {
      const a = a0 + z * .035 * (k - .5), L = Math.max(W, H) * .8 * lang, f = k < .55 ? [255, 170, 70] : [120, 160, 255];
      const g = c.createLinearGradient(cx, cy, cx + Math.cos(a) * L, cy + Math.sin(a) * L);
      g.addColorStop(0, rgba(f, .2 * kraft)); g.addColorStop(1, rgba(f, 0));
      c.fillStyle = g; c.beginPath(); c.moveTo(cx, cy); c.lineTo(cx + Math.cos(a - br) * L, cy + Math.sin(a - br) * L); c.lineTo(cx + Math.cos(a + br) * L, cy + Math.sin(a + br) * L); c.closePath(); c.fill();
    }
    for (const [seite, f] of [[-1, [255, 153, 0]], [1, [0, 140, 255]]]) kegel(c, W / 2 + seite * W * .2, H * 1.04, -Math.PI / 2 + seite * (.42 - z * .05), .06, H * 1.35, f, .45 * ein * aus, 9);
    const schein = c.createRadialGradient(cx, cy, 0, cx, cy, W * .5);
    schein.addColorStop(0, `rgba(255,165,60,${(.3 * licht * aus).toFixed(3)})`); schein.addColorStop(.45, `rgba(60,110,255,${(.09 * licht * aus).toFixed(3)})`); schein.addColorStop(1, "rgba(0,0,0,0)");
    c.fillStyle = schein; c.fillRect(0, 0, W, H);
    /* Staub im Licht: schwebende Teilchen, die großen unscharf wie vor dem Objektiv */
    if (!this.staub) this.staub = Array.from({ length: 80 }, () => ({ x: Math.random(), y: Math.random(), r: 1 + Math.pow(Math.random(), 3) * 16, v: .004 + Math.random() * .012, k: Math.random() * 100 }));
    for (const p of this.staub) {
      const x = (p.x + Math.sin(z * .2 + p.k) * .012) * W, y = (((p.y - z * p.v) % 1) + 1) % 1 * H, gross = p.r > 9;
      const a = (.06 + .24 * rausch3(p.k, 0, z * .5)) * ein * aus * (gross ? .4 : 1);
      const g = c.createRadialGradient(x, y, 0, x, y, p.r); g.addColorStop(0, `rgba(255,222,175,${a.toFixed(3)})`); g.addColorStop(gross ? .75 : .3, `rgba(255,200,140,${(a * .55).toFixed(3)})`); g.addColorStop(1, "rgba(255,200,140,0)");
      c.fillStyle = g; c.beginPath(); c.arc(x, y, p.r, 0, Math.PI * 2); c.fill();
    }
    c.globalCompositeOperation = "source-over";
    /* das Logo: aus der Tiefe herein, aus dem Dunkel ins Licht, am Ende ein Schritt auf den Zuschauer zu */
    const winkel = (1 - ein) * -.8 + Math.sin(z * .7) * .05, mass = (1.35 - .35 * ein) * (1 + z * .01) * (1 + nah * .16), k = fs / 120;
    const ex = (-Math.sin(winkel) * 1.5 + .3) * k, ey = 1.15 * k, hell = `brightness(${(.1 + .9 * licht).toFixed(3)})`;
    const logo = (spiegel) => {
      c.save(); c.translate(cx, spiegel ? cy + hoch * mass * 1.02 : cy);
      c.transform(Math.cos(winkel) * mass, Math.sin(winkel) * .16 * mass, 0, (spiegel ? -1 : 1) * mass, 0, 0);
      const a0 = c.globalAlpha;
      for (let i = 30; i >= 1; i--) {
        c.globalAlpha = a0; c.drawImage(flanke, -breit / 2 + ex * i, -hoch / 2 + ey * i);
        if (i < 14) { c.globalAlpha = a0 * (1 - i / 14) * .9 * licht; c.drawImage(kante, -breit / 2 + ex * i, -hoch / 2 + ey * i); }
      }
      c.globalAlpha = a0; c.filter = hell; c.drawImage(front, -breit / 2, -hoch / 2); c.filter = "none";
      const p = klemme((z - 2) / 1.2);
      if (!spiegel && p > 0 && p < 1) {
        const g = glanz.getContext("2d"), x = -breit * .2 + p * breit * 1.4;
        g.globalCompositeOperation = "source-over"; g.clearRect(0, 0, breit, hoch);
        const gr = g.createLinearGradient(x - fs * .5, 0, x + fs * .5, hoch * .4);
        gr.addColorStop(0, "rgba(255,255,255,0)"); gr.addColorStop(.5, "rgba(255,255,255,.9)"); gr.addColorStop(1, "rgba(255,255,255,0)");
        g.fillStyle = gr; g.fillRect(0, 0, breit, hoch); g.globalCompositeOperation = "destination-in"; g.drawImage(front, 0, 0);
        c.globalCompositeOperation = "lighter"; c.drawImage(glanz, -breit / 2, -hoch / 2); c.globalCompositeOperation = "source-over";
      }
      c.restore();
    };
    c.globalAlpha = (this.halten ? .06 : .13) * ein * aus; logo(true);
    const boden = c.createLinearGradient(0, cy + hoch * mass * .5, 0, cy + hoch * mass * 1.3);
    boden.addColorStop(0, "rgba(2,3,6,0)"); boden.addColorStop(1, `rgba(2,3,6,${(.98 * aus).toFixed(3)})`);
    c.globalAlpha = 1; c.fillStyle = boden; c.fillRect(0, cy + hoch * mass * .5, W, hoch * mass);
    c.globalAlpha = ein * aus; logo(false);
    /* Objektivstreifen und Funkeln, wenn der Glanz am PRO ankommt */
    const fl = klemme(1 - Math.abs(z - 3.1) / .55);
    if (fl > 0) {
      const sx = cx + (breit / 2 - fs * .22) * Math.cos(winkel) * mass, sy = cy - hoch * .3 * mass;
      c.globalCompositeOperation = "lighter"; c.globalAlpha = aus;
      c.save(); c.translate(sx, sy); c.scale(16, 1);
      const st = c.createRadialGradient(0, 0, 0, 0, 0, fs * .2); st.addColorStop(0, `rgba(190,215,255,${(.5 * fl).toFixed(3)})`); st.addColorStop(1, "rgba(120,160,255,0)");
      c.fillStyle = st; c.beginPath(); c.arc(0, 0, fs * .2, 0, Math.PI * 2); c.fill(); c.restore();
      const linie = c.createLinearGradient(0, 0, W, 0); linie.addColorStop(0, "rgba(150,190,255,0)"); linie.addColorStop(klemme(sx / W), `rgba(220,235,255,${(.85 * fl).toFixed(3)})`); linie.addColorStop(1, "rgba(150,190,255,0)");
      c.fillStyle = linie; c.fillRect(0, sy - 1, W, 2);
      const kern = c.createRadialGradient(sx, sy, 0, sx, sy, fs * .4); kern.addColorStop(0, `rgba(255,244,220,${(.95 * fl).toFixed(3)})`); kern.addColorStop(1, "rgba(255,170,60,0)");
      c.fillStyle = kern; c.beginPath(); c.arc(sx, sy, fs * .4, 0, Math.PI * 2); c.fill();
      for (const [kk, r, f] of [[.6, .05, "120,200,255"], [1.2, .09, "255,170,80"], [1.7, .035, "180,120,255"]]) {
        const gx = sx + (cx - sx) * kk * 2, gy = sy + (cy - sy) * kk * 2, g = c.createRadialGradient(gx, gy, 0, gx, gy, fs * r);
        g.addColorStop(0, `rgba(${f},${(.12 * fl).toFixed(3)})`); g.addColorStop(.8, `rgba(${f},${(.08 * fl).toFixed(3)})`); g.addColorStop(1, `rgba(${f},0)`);
        c.fillStyle = g; c.beginPath(); c.arc(gx, gy, fs * r, 0, Math.PI * 2); c.fill();
      }
      c.globalCompositeOperation = "source-over";
    }
    /* Unterzeile: läuft mit wachsendem Buchstabenabstand auf */
    const u = sanft(klemme((z - 2.2) / 1.4));
    c.globalAlpha = u * aus; c.fillStyle = "#c9d2de"; c.font = `600 ${Math.round(fs * .16)}px Barlow`; c.textAlign = "center";
    c.letterSpacing = `${Math.round(fs * (.02 + .07 * u))}px`; c.fillText(this.halten ? "POWERED BY" : (rueckruf.vorspannZeile?.() ?? "Partymodus").toUpperCase(), W / 2, cy + hoch * mass * .62); c.letterSpacing = "0px";
    if (this.halten) {
      /* der Urheber groß unter dem Logo, mit warmem Schein */
      const v = sanft(klemme((z - 2.8) / 1.2)), y = cy + hoch * mass * .62 + fs * .62;
      c.font = `700 ${Math.round(fs * .52)}px "Chakra Petch"`; c.globalAlpha = v;
      c.shadowColor = "rgba(255,153,0,.55)"; c.shadowBlur = fs * .25;
      const gr = c.createLinearGradient(0, y - fs * .45, 0, y + fs * .05); gr.addColorStop(0, "#ffffff"); gr.addColorStop(.55, "#d9e0ea"); gr.addColorStop(1, "#8d97a6");
      c.fillStyle = gr; c.fillText("HalloWelt42", W / 2, y); c.shadowBlur = 0;
    }
    c.textAlign = "start";
    /* Abblende: warmes Aufleuchten, dann gibt die Bühne den Effekt frei */
    const blitz = klemme(1 - Math.abs(z - (D - .8)) / .5);
    if (blitz > 0) {
      c.globalAlpha = 1; c.globalCompositeOperation = "lighter";
      const b = c.createRadialGradient(cx, cy, 0, cx, cy, W * .65); b.addColorStop(0, `rgba(255,215,160,${(.5 * blitz).toFixed(3)})`); b.addColorStop(1, "rgba(255,150,60,0)");
      c.fillStyle = b; c.fillRect(0, 0, W, H); c.globalCompositeOperation = "source-over";
    }
    /* Filmkorn, Vignette, Kinobalken */
    if (!this.korn) { this.korn = document.createElement("canvas"); this.korn.width = this.korn.height = 256; const g = this.korn.getContext("2d"), d = g.createImageData(256, 256); for (let i = 0; i < d.data.length; i += 4) { const v = Math.random() * 255; d.data[i] = d.data[i + 1] = d.data[i + 2] = v; d.data[i + 3] = 255; } g.putImageData(d, 0, 0); }
    const m = c.createPattern(this.korn, "repeat"); m.setTransform(new DOMMatrix().translateSelf(Math.random() * 256, Math.random() * 256));
    c.globalAlpha = .05 * aus; c.globalCompositeOperation = "overlay"; c.fillStyle = m; c.fillRect(0, 0, W, H); c.globalCompositeOperation = "source-over";
    const vg = c.createRadialGradient(cx, H / 2, Math.min(W, H) * .35, cx, H / 2, Math.hypot(W, H) * .6); vg.addColorStop(0, "rgba(0,0,0,0)"); vg.addColorStop(1, "rgba(0,0,0,.65)");
    c.globalAlpha = aus; c.fillStyle = vg; c.fillRect(0, 0, W, H);
    const balken = H * .1 * sanft(klemme(z / .8));
    c.globalAlpha = aus; c.fillStyle = "#000"; c.fillRect(0, 0, W, balken); c.fillRect(0, H - balken, W, balken);
    c.restore();
  },
};


/* ═══════════ Zeichnen ═══════════ */
const UEBERBLEND = 1.2;
const GRUPPEN = { chill: EFFEKTE.flatMap((e, i) => e.gruppe === "chill" ? [i] : []), effekt: EFFEKTE.flatMap((e, i) => e.gruppe === "effekt" ? [i] : []) };
const REIHE = [...GRUPPEN.chill, ...GRUPPEN.effekt];
/* Modus aus dem Takt: nach 16 erkannten Schlägen eines Titels entscheidet das Tempo, schnelle Titel bekommen den
   Effekt-Modus, ruhige den Chill-Modus. Die Wahl gilt bis zum nächsten Titel; eine Hand an der Gruppentaste geht vor */
const TAKT_GRENZE = 110, TAKT_SCHLAEGE = 16;
function modusAusTakt() {
  if (!zustand.taktwahl || zustand.taktEntschieden || !hoeren.bpm || hoeren.zaehler < TAKT_SCHLAEGE) return;
  zustand.taktEntschieden = true;
  const ziel = hoeren.bpm >= TAKT_GRENZE ? "effekt" : "chill";
  if (ziel !== zustand.gruppe) gruppeWechseln();
}
function neuerTitel() { zustand.taktEntschieden = false; hoeren.abstaende = []; hoeren.bpm = 0; hoeren.zaehler = 0; }
let blitzZuletzt = 0, blitzWert = 0, blitzZaehler = -1;
function zeichnen(t, dt) {
  hoeren.schritt(t, dt);
  const s = STAERKE[zustand.staerke].k;
  if (zustand.automatik && hoeren.zaehler > 0 && hoeren.zaehler % 32 === 0 && zustand.autoZuletzt !== hoeren.zaehler) {
    const liste = GRUPPEN[zustand.gruppe]; zustand.autoZuletzt = hoeren.zaehler; effektWaehlen(liste[(liste.indexOf(zustand.effekt) + 1) % liste.length]);
  }
  modusAusTakt();
  zustand.ueberblend = Math.min(1, zustand.ueberblend + dt / UEBERBLEND);

  l.setTransform(1, 0, 0, 1, 0, 0); l.globalCompositeOperation = "source-over"; l.globalAlpha = 1; l.clearRect(0, 0, ebene.width, ebene.height);
  c.setTransform(DPR, 0, 0, DPR, 0, 0); c.globalAlpha = 1; c.globalCompositeOperation = "source-over"; c.clearRect(0, 0, W, H);
  const aktiv = [[zustand.effekt, sanft(zustand.ueberblend)]];
  if (zustand.vorEffekt >= 0 && zustand.ueberblend < 1) aktiv.unshift([zustand.vorEffekt, 1 - sanft(zustand.ueberblend)]);
  for (const [nr, a] of aktiv) { l.globalCompositeOperation = "lighter"; l.globalAlpha = 1; EFFEKTE[nr].malen(t, s * a, dt); }
  l.globalAlpha = 1; l.globalCompositeOperation = "source-over";
  dunstAuf(t, aktiv.reduce((x, [nr, a]) => x + a * (EFFEKTE[nr].dunst ?? .7), 0));
  for (const [nr, a] of aktiv) if (EFFEKTE[nr].grund) { c.globalAlpha = a; EFFEKTE[nr].grund(t); }
  c.globalAlpha = 1;
  c.imageSmoothingQuality = "high"; c.globalCompositeOperation = "lighter"; c.drawImage(ebene, 0, 0, W, H);
  c.globalCompositeOperation = "source-over";
  for (const [nr, a] of aktiv) if (EFFEKTE[nr].scharf) { c.globalAlpha = a; EFFEKTE[nr].scharf(t, s, dt); c.globalCompositeOperation = "source-over"; }
  c.globalAlpha = 1;

  /* Blitz: nur auf starke erkannte Schläge, höchstens drei je Sekunde, in Farbe statt grellem Weiß */
  if (zustand.blitz && !hoeren.frei && hoeren.zaehler !== blitzZaehler && hoeren.pulse > .8 && t - blitzZuletzt > .34) { blitzZuletzt = t; blitzZaehler = hoeren.zaehler; blitzWert = .42; }
  if (blitzWert > .01) { c.fillStyle = rgba(farbe(0), blitzWert * s); c.fillRect(0, 0, W, H); blitzWert *= Math.exp(-dt * 16); }
  auftakt.zeichnen(t);
}

/* ═══════════ Wahl ═══════════ */
function effektWaehlen(i) {
  if (i === zustand.effekt || !EFFEKTE[i]) return;
  zustand.vorEffekt = zustand.effekt; zustand.effekt = i; zustand.ueberblend = 0;
  const e = EFFEKTE[i]; zustand.zuletzt[e.gruppe] = i;
  if (e.gruppe !== zustand.gruppe) { zustand.gruppe = e.gruppe; if (e.gruppe === "effekt") auftakt.starten(); }
  melden();
}
function gruppeWechseln(vonHand) { if (vonHand) zustand.taktEntschieden = true; effektWaehlen(zustand.zuletzt[zustand.gruppe === "effekt" ? "chill" : "effekt"]); }
function effektSchritt(d) { const i = REIHE.indexOf(zustand.effekt); effektWaehlen(REIHE[(i + d + REIHE.length) % REIHE.length]); }

/* ═══════════ Cover des laufenden Titels und seine Farben; ohne Bild ein ruhiges Muster aus der Palette ═══════════ */
function coverSetzen(bild) {
  const g = coverLeinwand.getContext("2d"), n = coverLeinwand.width;
  if (bild) g.drawImage(bild, 0, 0, n, n);
  else {
    const f = PALETTEN[0].farben; g.fillStyle = "#140a20"; g.fillRect(0, 0, n, n);
    f.forEach((x, i) => { const px = n * [.3, .72, .5, .8][i], py = n * [.28, .38, .75, .8][i], r = g.createRadialGradient(px, py, 0, px, py, n * .5); r.addColorStop(0, x + "cc"); r.addColorStop(1, x + "00"); g.fillStyle = r; g.fillRect(0, 0, n, n); });
    g.strokeStyle = "rgba(255,255,255,.16)"; g.lineWidth = 2; for (let r = n * .1; r < n * .7; r += n * .06) { g.beginPath(); g.arc(n / 2, n / 2, r, 0, Math.PI * 2); g.stroke(); }
  }
  /* je Viertel der Mittelwert, kräftig gesättigt; ein fremdes Bild ohne Freigabe sperrt das Auslesen, dann bleibt die Palette */
  try {
    const d = g.getImageData(0, 0, n, n).data;
    zustand.coverFarben = [[0, 0], [1, 0], [0, 1], [1, 1]].map(([vx, vy]) => {
      let r = 0, gg = 0, b = 0, z = 0;
      for (let y = vy * n / 2; y < (vy + 1) * n / 2; y += 8) for (let x = vx * n / 2; x < (vx + 1) * n / 2; x += 8) { const i = (y * n + x) * 4; r += d[i]; gg += d[i + 1]; b += d[i + 2]; z++; }
      const f = [r / z, gg / z, b / z], m = Math.max(...f) || 1; return f.map((v) => Math.min(255, Math.pow(v / m, 1.8) * 255));
    });
  } catch { zustand.coverFarben = PALETTEN[0].farben.map(rgb); }
}
coverSetzen(null);

return {
  EFFEKTE, GRUPPEN, PALETTEN, STAERKE, hoeren, zustand,
  zeichnen, groesse, effektWaehlen, gruppeWechseln, effektSchritt, neuerTitel, coverSetzen,
  vorspann() { auftakt.start = null; auftakt.starten(); },
  eigeneFarben: () => !!EFFEKTE[zustand.effekt].eigeneFarben,
  farben,
};
}
