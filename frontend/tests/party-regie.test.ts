import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { Regie } from "../src/lib/party/regie";
import { EFFEKTE, GRUPPEN } from "../src/lib/party/verzeichnis";
import { MALER } from "../src/lib/party/licht/effekte/alle.js";
import type { Klangquelle } from "../src/lib/party/klangabgriff";
import type { PartyWahl } from "../src/lib/party/wahl";

// Die Regie des Partymodus entscheidet ohne Leiste und ohne Zeichner (RAD-182)
const stille: Klangquelle = { ctx: null, analysator: null, daten: null, welle: null, laeuft: false, lesen() {}, probenLesen() {} };
const nr = (id: string) => EFFEKTE.findIndex((e) => e.id === id);
const wahl = (teil: Partial<PartyWahl> = {}): PartyWahl => ({ gruppe: "chill", zuletzt: { chill: 5, effekt: 0 }, effekt: 5, palette: 0, staerke: 2, blitz: false, automatik: false, taktwahl: false, ...teil });

describe("Regie", () => {
  beforeEach(() => { vi.stubGlobal("document", { createElement: () => ({ width: 0, height: 0, getContext: () => null }) }); });
  afterEach(() => { vi.unstubAllGlobals(); });

  it("kennt zu jedem Effekt einen Maler der Lichtbühne", () => {
    expect(Object.keys(MALER).sort()).toEqual(EFFEKTE.map((e) => e.id).sort());
    for (const e of EFFEKTE) expect((MALER as Record<string, { id: string }>)[e.id].id).toBe(e.id);
  });
  it("merkt sich beim Wählen Modus und letzten Effekt und meldet es", () => {
    const melden = vi.fn(), w = wahl(), r = new Regie(stille, w, melden);
    r.effektWaehlen(nr("strudel"));
    expect(w).toMatchObject({ gruppe: "effekt", effekt: nr("strudel"), zuletzt: { chill: 5, effekt: nr("strudel") } });
    r.effektWaehlen(nr("strudel"));
    expect(melden).toHaveBeenCalledTimes(1);
    r.gruppeWechseln(true);
    expect(w).toMatchObject({ gruppe: "chill", effekt: 5 });
  });
  it("blättert über die Grenze der Modi hinweg im Kreis", () => {
    const w = wahl({ effekt: GRUPPEN.chill[0] }), r = new Regie(stille, w, () => {});
    r.effektSchritt(-1);
    expect(w.effekt).toBe(GRUPPEN.effekt.at(-1));
    r.effektSchritt(1);
    expect(w.effekt).toBe(GRUPPEN.chill[0]);
  });
  it("wählt den Modus nach 16 Schlägen aus dem Tempo, bis zum nächsten Titel nur einmal", () => {
    const w = wahl({ taktwahl: true }), r = new Regie(stille, w, () => {});
    r.ohr.schritt = () => {};
    Object.assign(r.ohr, { bpm: 128, sicher: 15 }); r.schritt(0, .016);
    expect(w.gruppe).toBe("chill");
    r.ohr.sicher = 16; r.schritt(0, .016);
    expect(w.gruppe).toBe("effekt");
    r.ohr.bpm = 90; r.schritt(0, .016);
    expect(w.gruppe).toBe("effekt");
    r.neuerTitel(); Object.assign(r.ohr, { bpm: 90, sicher: 16 }); r.schritt(0, .016);
    expect(w.gruppe).toBe("chill");
  });
  it("wechselt mit der Automatik alle 32 Schläge genau einmal", () => {
    const w = wahl({ automatik: true }), r = new Regie(stille, w, () => {});
    r.ohr.schritt = () => {};
    r.ohr.zaehler = 32; r.schritt(0, .016); r.schritt(0, .016);
    expect(w.effekt).toBe(GRUPPEN.chill[1]);
  });
  it("blitzt nur auf erkannte starke Schläge, höchstens drei je Sekunde", () => {
    const r = new Regie(stille, wahl({ blitz: true }), () => {});
    r.ohr.schritt = () => {};
    Object.assign(r.ohr, { pulse: .9, frei: false, zaehler: 1 }); r.schritt(1, .016);
    expect(r.blitz).toBeCloseTo(.42);
    r.ohr.zaehler = 2; r.schritt(1.1, .016);
    expect(r.blitz).toBeLessThan(.42);
    r.ohr.zaehler = 3; r.schritt(1.4, .016);
    expect(r.blitz).toBeCloseTo(.42);
  });
});
