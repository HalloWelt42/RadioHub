import { describe, expect, it } from "vitest";
import { BrowserEreignisablage, SILVESTER_VORGABE } from "../src/lib/ereignisse/ablage";
import { aktueller, FEIER_MS, naechster, stellen, stufe, uhr, type Ereignis } from "../src/lib/ereignisse/rechnen";
import { fluechtigerSpeicher } from "../src/lib/radio/statisch/speicher";

const um = (...a: [number, number, number, number?, number?, number?]) => new Date(...(a as [number, number])).getTime();
const eigenes: Ereignis = { id: "a", name: "Fest", datum: "2027-07-03", zeit: "18:30", jaehrlich: false, symbol: "fa-star", vorlauf_tage: 30, aktiv: true };

describe("Ereignisse", () => {
  it("Silvester zählt auf den Jahreswechsel, feiert eine Minute und zählt dann aufs nächste Jahr", () => {
    const neujahr = um(2027, 0, 1);
    expect(naechster(SILVESTER_VORGABE, um(2026, 11, 23))).toBe(neujahr);
    expect(naechster(SILVESTER_VORGABE, neujahr + FEIER_MS - 1)).toBe(neujahr);
    expect(naechster(SILVESTER_VORGABE, neujahr + FEIER_MS)).toBe(um(2028, 0, 1));
  });
  it("ein einmaliges Ereignis ist danach vorbei, der 29. Februar fällt sonst auf den 28.", () => {
    expect(naechster(eigenes, um(2027, 6, 3, 18, 0))).toBe(um(2027, 6, 3, 18, 30));
    expect(naechster(eigenes, um(2027, 6, 3, 18, 31))).toBeNull();
    expect(naechster({ datum: "2024-02-29", zeit: "12:00", jaehrlich: true }, um(2027, 0, 5))).toBe(um(2027, 1, 28, 12));
  });
  it("zeigt das nächste im Vorlauf, ausgeschaltete und zu ferne nicht", () => {
    const jetzt = um(2026, 11, 23), bald = { ...eigenes, datum: "2026-12-24", zeit: "18:00" };
    expect(aktueller([SILVESTER_VORGABE, eigenes], jetzt)?.ereignis.id).toBe("silvester");
    expect(aktueller([SILVESTER_VORGABE, bald], jetzt)?.ereignis.id).toBe("a");
    expect(aktueller([{ ...SILVESTER_VORGABE, aktiv: false }, eigenes], jetzt)).toBeNull();
    expect(aktueller([{ ...SILVESTER_VORGABE, vorlauf_tage: 7 }], jetzt)).toBeNull();
  });
  it("ein langes Feiern macht erst Platz, wenn sich das folgende einblendet", () => {
    const zehn = 10 * 60_000, neujahr = um(2027, 0, 1), danach = { ...eigenes, datum: "2027-01-01", zeit: "00:08" };
    expect(aktueller([SILVESTER_VORGABE, danach], neujahr + 2.5 * 60_000, zehn)?.ereignis.id).toBe("silvester");
    expect(aktueller([danach, SILVESTER_VORGABE], neujahr + 3 * 60_000, zehn)?.ereignis.id).toBe("a");
    expect(aktueller([SILVESTER_VORGABE], neujahr + zehn - 1, zehn)?.ziel).toBe(neujahr);
    expect(aktueller([SILVESTER_VORGABE], neujahr + zehn, zehn)).toBeNull();                  // bis zum nächsten Vorlauf
  });
  it("blendet sich fünf Minuten vorher ein und in der letzten Minute noch einmal", () => {
    expect([300_001, 300_000, 60_001, 60_000, 0, -5000].map(stufe)).toEqual([0, 1, 1, 2, 2, 2]);
  });
  it("die Null erscheint genau im Zeitpunkt", () => {
    expect(stellen(1)).toEqual({ tage: 0, stunden: 0, minuten: 0, sekunden: 1 });
    expect(stellen(0).sekunden).toBe(0);
    expect(stellen(-500).sekunden).toBe(0);
    expect(uhr(86_400_000 - 1000)).toBe("23:59:59");
  });
  it("Basic: Silvester ist von selbst da, bleibt beim Löschen und lässt sich nur aus- und umstellen", async () => {
    const a = new BrowserEreignisablage(fluechtigerSpeicher(), () => "neu");
    await a.speichern({ ...eigenes, name: "  Mein   Fest " });
    await a.speichern({ ...SILVESTER_VORGABE, datum: "2030-05-05", aktiv: false }, "silvester");
    await a.loeschen("silvester");
    expect((await a.liste()).map((e) => [e.id, e.name, e.datum, e.aktiv])).toEqual([["silvester", "", "2027-01-01", false], ["neu", "Mein Fest", "2027-07-03", true]]);
    await a.loeschen("neu");
    expect((await a.liste()).length).toBe(1);
  });
});
