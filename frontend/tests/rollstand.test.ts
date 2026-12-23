import { describe, expect, it } from "vitest";
import { Rollstand } from "../src/lib/rollstand";

/** Rollendes Element zum Schein: meldet wie der Browser jedes Rollen */
class Knoten extends EventTarget {
  scrollTop = 0;
  rollen(oben: number) { this.scrollTop = oben; this.dispatchEvent(new Event("scroll")); }
}
const knoten = () => new Knoten() as Knoten & HTMLElement;
const LAUTE = { uebersicht: "kuenstler", suche: "laute" };

describe("Rollstand der Übersicht", () => {
  it("steht nach dem Zurückgehen wieder an derselben Stelle", () => {
    const stand = new Rollstand(), vorher = knoten(), nachher = knoten();
    const h = stand.halten(vorher, LAUTE);
    vorher.rollen(1100);
    h.destroy();
    stand.halten(nachher, LAUTE);
    expect(nachher.scrollTop).toBe(1100);
  });

  it("beginnt bei neuem Suchwort und in einer anderen Übersicht oben", () => {
    const stand = new Rollstand(), k = knoten();
    const h = stand.halten(k, LAUTE);
    k.rollen(500);
    h.update({ uebersicht: "alben", suche: "laute" });
    expect(k.scrollTop).toBe(0);
    h.update(LAUTE);
    expect(k.scrollTop).toBe(500);
    h.update({ uebersicht: "kuenstler", suche: "leise" });
    expect(k.scrollTop).toBe(0);
  });

  it("vergisst die Stelle auf Wunsch und merkt nach dem Abbau nichts mehr", () => {
    const stand = new Rollstand(), k = knoten();
    const h = stand.halten(k, LAUTE);
    k.rollen(300);
    stand.vergessen("kuenstler");
    expect(stand.oben(LAUTE)).toBe(0);
    h.destroy();
    k.rollen(200);
    expect(stand.oben(LAUTE)).toBe(0);
  });
});
