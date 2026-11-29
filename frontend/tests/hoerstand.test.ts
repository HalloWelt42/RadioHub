// Hörstand (RAD-167): der zuletzt gehörte Sender je Gerät; ob er noch lief; die Stelle im Puffer nur, solange er läuft,
// höchstens alle paar Sekunden, beim Verschwinden der Seite sofort; Kaputtes im Speicher gilt als nichts.
import { beforeEach, describe, expect, it, vi } from "vitest";

const speicher = vi.hoisted(() => {
  const m = new Map<string, string>();
  (globalThis as { localStorage?: unknown }).localStorage = { getItem: (k: string) => m.get(k) ?? null, setItem: (k: string, v: string) => { m.set(k, v); },
    removeItem: (k: string) => { m.delete(k); }, clear: () => m.clear() };
  return m;
});
import { hoerenEndet, hoerstand, senderSpielt, stelleMerken, STELLE_TAKT_MS } from "../src/lib/hoerstand";

beforeEach(() => { speicher.clear(); vi.useFakeTimers(); vi.setSystemTime(1_000_000); });

describe("Hörstand", () => {
  it("merkt den Sender, ob er läuft, und die Stelle im Puffer", () => {
    senderSpielt({ uuid: "s1", name: "Sender 1", url: "http://s1.test/" });
    expect(hoerstand()).toEqual({ sender: { uuid: "s1", name: "Sender 1", url: "http://s1.test/" }, spielt: true, puffer: null });
    stelleMerken({ sitzung: "a", sekunde: 120 });
    expect(hoerstand()?.puffer).toEqual({ sitzung: "a", sekunde: 120 });
    vi.setSystemTime(1_000_000 + STELLE_TAKT_MS - 1);
    stelleMerken({ sitzung: "a", sekunde: 125 });
    expect(hoerstand()?.puffer?.sekunde).toBe(120);
    stelleMerken({ sitzung: "a", sekunde: 126 }, true);
    expect(hoerstand()?.puffer?.sekunde).toBe(126);
  });

  it("gewollt beendet: der Sender bleibt, er läuft nicht; die Stelle wird danach nicht mehr geschrieben", () => {
    senderSpielt({ uuid: "s1" });
    hoerenEndet();
    expect(hoerstand()).toMatchObject({ sender: { uuid: "s1" }, spielt: false });
    stelleMerken({ sitzung: "a", sekunde: 5 }, true);
    expect(hoerstand()?.puffer).toBeNull();
  });

  it("Kaputtes im Speicher gilt als nichts", () => {
    localStorage.setItem("radiohub_hoerstand", "{kaputt");
    expect(hoerstand()).toBeNull();
    localStorage.setItem("radiohub_hoerstand", JSON.stringify({ sender: { name: "ohne Kennung" }, spielt: true }));
    expect(hoerstand()).toBeNull();
  });
});
