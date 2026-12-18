import { describe, expect, it } from "vitest";
import { wahlPruefen, type PartyWahl } from "../src/lib/party/wahl";

// Modus je Effekt wie auf der Bühne: kommen Effekte dazu, verschieben sich die Nummern (RAD-182)
const GRUPPEN = ["effekt", "effekt", "effekt", "effekt", "effekt", "chill", "chill", "effekt", "effekt", "effekt", "effekt", "chill"];
const wahl = (teil: Partial<PartyWahl>): PartyWahl => ({ gruppe: "chill", zuletzt: { chill: 5, effekt: 0 }, effekt: 5, palette: 0, staerke: 2, blitz: false, automatik: false, taktwahl: true, ...teil });

describe("wahlPruefen", () => {
  it("lässt eine passende Wahl unverändert", () => {
    const w = wahl({ gruppe: "chill", zuletzt: { chill: 11, effekt: 8 }, effekt: 11 });
    wahlPruefen(w, GRUPPEN, 5);
    expect(w).toMatchObject({ gruppe: "chill", effekt: 11, zuletzt: { chill: 11, effekt: 8 } });
  });
  it("setzt einen verschobenen Effekt, der nicht mehr zum Modus gehört, auf den gemerkten des Modus", () => {
    const w = wahl({ gruppe: "chill", zuletzt: { chill: 9, effekt: 2 }, effekt: 9 });
    wahlPruefen(w, GRUPPEN, 5);
    expect(w.zuletzt.chill).toBe(5);
    expect(w.effekt).toBe(5);
    expect(w.zuletzt.effekt).toBe(2);
  });
  it("fängt Nummern außerhalb der Liste und kaputte Werte ab", () => {
    const w = wahl({ gruppe: "effekt", zuletzt: { chill: 99, effekt: -1 }, effekt: 42, palette: 9, staerke: 7 });
    wahlPruefen(w, GRUPPEN, 5);
    expect(w).toMatchObject({ effekt: 0, zuletzt: { chill: 5, effekt: 0 }, palette: 0, staerke: 2 });
  });
});
