// Ersatzcover für Titel ohne Bild (RAD-182): ein schräger Farbverlauf, zufällig, aber fest je Titel, damit derselbe Titel
// immer gleich aussieht. Eine Wahl der Farben für beide Darstellungen: Leinwand der Effekte und Titelkarte (CSS).

export interface Verlauf {
  /** Farbton, Sättigung, Helligkeit; von einer Ecke zur anderen */
  farben: readonly (readonly [number, number, number])[];
  /** Grad wie in CSS, immer deutlich schräg */
  winkel: number;
}

/** gleichmäßig verteilte Zahlen 0 bis 1 aus einem Text */
function zufall(text: string): () => number {
  let z = 2166136261;
  for (let i = 0; i < text.length; i++) z = Math.imul(z ^ text.charCodeAt(i), 16777619);
  return () => {
    z = (z + 0x6d2b79f5) | 0;
    let t = Math.imul(z ^ (z >>> 15), 1 | z);
    t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t;
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
}

export function verlauf(schluessel: string): Verlauf {
  const w = zufall(schluessel), ton = w() * 360, richtung = w() < .5 ? -1 : 1, schritt = 45 + w() * 55;
  const farbe = (n: number, hell: number) => [Math.round((ton + richtung * schritt * n + 720) % 360), Math.round(72 + w() * 20), hell] as const;
  return { farben: [farbe(0, 58), farbe(1, 46), farbe(2, 26)], winkel: Math.round((w() < .5 ? 120 : 210) + w() * 30) };
}

const hsl = ([h, s, l]: readonly [number, number, number], a = 1) => `hsla(${h}, ${s}%, ${l}%, ${a})`;

export function alsCss(schluessel: string): string {
  const v = verlauf(schluessel);
  return `linear-gradient(${v.winkel}deg, ${v.farben.map((f) => hsl(f)).join(", ")})`;
}

/** füllt ein Quadrat der Kante n: Verlauf von Ecke zu Ecke, darüber quer dazu breite, weiche Bahnen */
export function malen(g: CanvasRenderingContext2D, n: number, schluessel: string): void {
  const v = verlauf(schluessel), a = (v.winkel - 90) * Math.PI / 180, x = Math.cos(a), y = Math.sin(a);
  const halb = (Math.abs(x) + Math.abs(y)) * n / 2, m = n / 2;
  const f = g.createLinearGradient(m - x * halb, m - y * halb, m + x * halb, m + y * halb);
  v.farben.forEach((farbe, i) => f.addColorStop(i / (v.farben.length - 1), hsl(farbe)));
  g.fillStyle = f; g.fillRect(0, 0, n, n);
  const w = zufall(`${schluessel}/bahnen`);
  for (let i = 0; i < 4; i++) {
    const mitte = (w() * 2 - 1) * halb, breite = n * (.06 + w() * .16);
    const b = g.createLinearGradient(m + x * (mitte - breite), m + y * (mitte - breite), m + x * (mitte + breite), m + y * (mitte + breite));
    b.addColorStop(0, "rgba(255,255,255,0)"); b.addColorStop(.5, `rgba(255,255,255,${(.06 + w() * .1).toFixed(3)})`); b.addColorStop(1, "rgba(255,255,255,0)");
    g.fillStyle = b; g.fillRect(0, 0, n, n);
  }
}
