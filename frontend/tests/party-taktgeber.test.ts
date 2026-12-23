import { describe, expect, it } from "vitest";
import { Taktgeber } from "../src/lib/party/taktgeber";

// Der Takt aus der Stärke der Anschläge (RAD-182): erkanntes Tempo und Lage der Schläge bei bekanntem Takt
function spielen(bpm: number, sekunden: number, fps = 60, takt = new Taktgeber(), ab = 0) {
  const schlaege: number[] = [], l = 60 / bpm;
  let t = ab;
  for (let i = 0; i < sekunden * fps; i++) {
    const dt = (1 / fps) * (1 + .3 * Math.sin(i * 1.7));
    t += dt;
    const seit = t % l, halb = t % (l / 2);
    if (takt.schritt(Math.exp(-seit * 30) + .25 * Math.exp(-halb * 40) + .05, dt, 110)) schlaege.push(t);
  }
  return { takt, schlaege, t, versatz: schlaege.slice(-10).map((s) => Math.abs(s / l - Math.round(s / l)) * l) };
}

describe("Taktgeber", () => {
  it.each([90, 104, 118, 128, 140])("erkennt %i Schläge je Minute und trifft ihre Lage", (bpm) => {
    const { takt, versatz } = spielen(bpm, 16);
    expect(takt.erkannt).toBe(true);
    expect(Math.abs(takt.bpm - bpm)).toBeLessThan(1.5);
    expect(Math.max(...versatz)).toBeLessThan(.05);
  });
  it("erkennt das Tempo auch bei 30 Bildern je Sekunde", () => {
    expect(Math.abs(spielen(128, 16, 30).takt.bpm - 128)).toBeLessThan(2);
  });
  it("folgt einem neuen Tempo", () => {
    const a = spielen(100, 14);
    expect(Math.abs(spielen(140, 20, 60, a.takt, a.t).takt.bpm - 140)).toBeLessThan(3);
  });
  it("läuft ohne Anschläge frei weiter und nennt kein Tempo", () => {
    const takt = new Taktgeber();
    let n = 0;
    for (let i = 0; i < 600; i++) if (takt.schritt(null, 1 / 60, 120)) n++;
    expect(takt.bpm).toBe(0);
    expect(takt.erkannt).toBe(false);
    expect(n).toBeGreaterThanOrEqual(19);
  });
});
