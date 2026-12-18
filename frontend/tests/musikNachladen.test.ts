// Seitenweises Nachladen der Musik (RAD-196): die Liste der Künstler hörte am Telefon nach der ersten Abfrage auf.
// Nachladen holt Seite um Seite, bis eine kurze Seite das Ende anzeigt, und verwirft Antworten einer alten Suche.
import { describe, expect, it } from "vitest";
import { Nachladen, SEITE } from "../src/lib/musik/nachladen.svelte";

const warten = () => new Promise((r) => setTimeout(r, 0));

function sammlung(n: number) {
  return Array.from({ length: n }, (_, i) => `K${String(i).padStart(4, "0")}`);
}

describe("Nachladen", () => {
  it("lädt über die erste Seite hinaus bis zum Ende der Sammlung", async () => {
    const alle = sammlung(SEITE * 2 + 17);
    const n = new Nachladen<string>(async (ab, grenze) => alle.slice(ab, ab + grenze), async () => alle.length);
    n.neu();
    await warten();
    expect(n.eintraege.length).toBe(SEITE);
    expect(n.gesamt).toBe(alle.length);
    for (let i = 0; i < 5; i++) { n.mehr(); await warten(); }
    expect(n.eintraege).toEqual(alle);
  });

  it("verwirft die Antwort einer älteren Suche", async () => {
    let suchwort = "a";
    const auftraege: { wort: string; fertig: (x: string[]) => void }[] = [];
    const n = new Nachladen<string>(
      (_ab, _grenze) => new Promise((fertig) => auftraege.push({ wort: suchwort, fertig })),
      async () => 0,
    );
    n.neu();
    suchwort = "b";
    n.neu();
    auftraege[1].fertig(["B"]);
    await warten();
    auftraege[0].fertig(["A"]);
    await warten();
    expect(n.eintraege).toEqual(["B"]);
  });
});
