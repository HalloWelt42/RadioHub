// Stand der Folgen (RAD-163): Meldungen von Wiedergabe und Haken landen sofort in der angezeigten Liste und in der
// Zahl ungehörter Folgen am Abo, ohne die Seite neu aufzurufen.
import { describe, expect, it } from "vitest";
import { Folgenliste } from "../src/lib/podcasts/folgenliste.svelte";
import { standFolgen, standMelden } from "../src/lib/podcasts/stand";
import type { Aboliste } from "../src/lib/podcasts/abos.svelte";
import type { Folge, Podcastquelle } from "../src/lib/podcasts";

const folge = (id: number, teil: Partial<Folge> = {}): Folge =>
  ({ id, aboId: 1, titel: `Folge ${id}`, beschreibung: "", dauer: 3000, datum: "", stelle: 0, gehoert: false, gespeichert: false,
     ablagePfad: "", groesse: 0, werbung: { anzahl: 0, dauer: 0 }, bild: "", ...teil }) as Folge;

function aufbau() {
  const quelle = { folgen: async () => ({ folgen: [folge(7), folge(8, { gehoert: true, stelle: 900 })], gesamt: 2, weiter: null }) } as unknown as Podcastquelle;
  const liste = new Folgenliste(quelle);
  const zahl = { ungehoert: 5 };
  const abos = { abo: () => zahl, aendern: (_: number, teil: { ungehoert: number }) => { zahl.ungehoert = teil.ungehoert; } } as unknown as Aboliste;
  return { liste, zahl, abos };
}

describe("Stand der Folgen", () => {
  it("die gemerkte Stelle erscheint sofort in der Liste", async () => {
    const { liste, abos } = aufbau();
    await liste.laden({});
    const ab = standFolgen(liste, abos);
    standMelden(7, { stelle: 1234 });
    expect(liste.folgen.find((f) => f.id === 7)?.stelle).toBe(1234);
    ab();
  });

  it("bis zum Ende gehört: gehört, Stelle 0, ein ungehörter weniger", async () => {
    const { liste, zahl, abos } = aufbau();
    await liste.laden({});
    const ab = standFolgen(liste, abos);
    standMelden(7, { gehoert: true, stelle: 0 });
    expect(liste.folgen.find((f) => f.id === 7)).toMatchObject({ gehoert: true, stelle: 0 });
    expect(zahl.ungehoert).toBe(4);
    ab();
  });

  it("Haken weg: die Stelle bleibt, ein ungehörter mehr; nach dem Abmelden folgt nichts mehr", async () => {
    const { liste, zahl, abos } = aufbau();
    await liste.laden({});
    const ab = standFolgen(liste, abos);
    standMelden(8, { gehoert: false });
    expect(liste.folgen.find((f) => f.id === 8)).toMatchObject({ gehoert: false, stelle: 900 });
    expect(zahl.ungehoert).toBe(6);
    ab();
    standMelden(8, { stelle: 1 });
    expect(liste.folgen.find((f) => f.id === 8)?.stelle).toBe(900);
  });
});
