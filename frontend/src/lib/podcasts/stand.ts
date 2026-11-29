// Änderungen am Stand einer Folge (RAD-163): Stelle und gehört ändern sich beim Hören (die Wiedergabe merkt die Stelle,
// am Ende gehört) und von Hand (Haken). Wer etwas ändert, meldet es hier; jede angezeigte Liste folgt sofort, samt der
// Zahl ungehörter Folgen am Abo. So zeigt die Liste den Stand, ohne die Seite neu aufzurufen.
import type { Aboliste } from "./abos.svelte";
import type { Folgenliste } from "./folgenliste.svelte";

export interface Standaenderung {
  stelle?: number;
  gehoert?: boolean;
}

type Hoerer = (id: number, teil: Standaenderung) => void;
const hoerer = new Set<Hoerer>();

/** eine Änderung am Stand der Folge `id` melden */
export function standMelden(id: number, teil: Standaenderung): void {
  for (const h of hoerer) {
    try {
      h(id, teil);
    } catch (e) {
      console.warn("Stand melden:", e);
    }
  }
}

/** Änderungen hören; liefert das Abmelden (für die Rückgabe eines $effect) */
export function beiStandAenderung(h: Hoerer): () => void {
  hoerer.add(h);
  return () => {
    hoerer.delete(h);
  };
}

/** Liste und Abozahlen einer Ansicht folgen den Änderungen; liefert das Abmelden */
export function standFolgen(liste: Folgenliste, abos: Aboliste): () => void {
  return beiStandAenderung((id, teil) => {
    const alt = liste.folgen.find((f) => f.id === id);
    if (!alt) return;
    if (teil.gehoert !== undefined && teil.gehoert !== alt.gehoert) {
      abos.aendern(alt.aboId, { ungehoert: Math.max(0, (abos.abo(alt.aboId)?.ungehoert ?? 0) + (teil.gehoert ? -1 : 1)) });
    }
    liste.aendern(id, teil);
  });
}
