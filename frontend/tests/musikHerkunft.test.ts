import { describe, expect, it } from "vitest";
import { ausschnittMit, folgt, herkunft, springt } from "../src/lib/musik/herkunft";

describe("Herkunft einer Spielreihe", () => {
  it("ist die Seite, auf der sie begann, auch bei magischen Listen", () => {
    for (const p of ["/musik/listen/abc", "/musik/listen/magisch-zufall", "/musik/album/1", "/musik/kuenstler/2"])
      expect(herkunft(p, "egal")).toEqual({ quellePfad: p });
  });
  it("merkt in der Übersicht das Suchwort", () => {
    expect(herkunft("/musik", " laute ")).toEqual({ quellePfad: "/musik", quelleSuche: "laute" });
    expect(herkunft("/musik")).toEqual({ quellePfad: "/musik", quelleSuche: "" });
  });
  it("gibt es außerhalb der Musik nicht", () => {
    expect(herkunft("/radio")).toBeNull();
    expect(herkunft("/musik/aufraeumen")).toBeNull();
  });
});

describe("Fokus", () => {
  it("bleibt in der Liste, in der man blättert, wenn nur der nächste Titel kommt", () => {
    expect(folgt(false, "/musik/listen/b", "/musik/listen/a")).toBe(false);
    expect(folgt(false, "/musik/listen/a", "/musik/listen/a")).toBe(true);
    expect(folgt(true, "/musik", "/musik/listen/magisch-zufall")).toBe(true);
  });
  it("springt nur frisch und nur für Musik", () => {
    expect(springt({ type: "musik", ts: 1000 }, 2000)).toBe(true);
    expect(springt({ type: "musik", ts: 1000 }, 60000)).toBe(false);
    expect(springt({ type: "radio", ts: 1000 }, 2000)).toBe(false);
    expect(springt(null)).toBe(false);
  });
});

describe("Ausschnitt einer langen Liste", () => {
  it("bleibt, wenn die Stelle schon zu sehen ist oder fehlt", () => {
    expect(ausschnittMit(10, 0, 200, 200)).toEqual({ von: 0, bis: 200 });
    expect(ausschnittMit(-1, 0, 200, 200)).toEqual({ von: 0, bis: 200 });
  });
  it("rückt zur Stelle, statt alles davor zu zeichnen", () => {
    expect(ausschnittMit(9000, 0, 200, 200)).toEqual({ von: 8950, bis: 9150 });
    expect(ausschnittMit(20, 8950, 9150, 200)).toEqual({ von: 0, bis: 200 });
  });
});
