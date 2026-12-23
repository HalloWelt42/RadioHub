// Ersatzcover (RAD-182): fest je Titel, verschieden zwischen Titeln, immer schräg.
import { describe, expect, it } from "vitest";
import { alsCss, verlauf } from "../src/lib/party/ersatzcover";

describe("Ersatzcover", () => {
  it("bleibt je Titel gleich und unterscheidet Titel", () => {
    expect(alsCss("a")).toBe(alsCss("a"));
    expect(new Set(Array.from({ length: 60 }, (_, i) => alsCss(`titel ${i}`))).size).toBeGreaterThan(55);
  });
  it("ist nie waagerecht oder senkrecht und die Farben liegen im Bereich", () => {
    for (let i = 0; i < 300; i++) {
      const v = verlauf(`t${i}`);
      expect(Math.min(v.winkel % 90, 90 - (v.winkel % 90))).toBeGreaterThanOrEqual(30);
      for (const [h, s, l] of v.farben) expect(h >= 0 && h <= 360 && s >= 70 && s <= 95 && l >= 20 && l <= 60).toBe(true);
    }
  });
});
