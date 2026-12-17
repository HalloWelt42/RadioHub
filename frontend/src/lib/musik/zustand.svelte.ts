// Gemeinsamer Zustand der Musikseite (RAD-182): das offene Titelmenü und ein Zähler, der nach jeder Änderung an der
// Sammlung steigt (gelöscht, zugeordnet, übernommen), damit jede Ansicht ihre Daten neu holt.
import type { Titel } from "./quelle";

class Musikzustand {
  /** offenes Menü eines Titels an einer Stelle des Bildschirms */
  menue = $state<{ titel: Titel; x: number; y: number } | null>(null);
  /** steigt nach jeder Änderung an der Sammlung */
  fassung = $state(0);

  geaendert(): void {
    this.fassung++;
  }

  menueOeffnen(titel: Titel, e: MouseEvent): void {
    const r = (e.currentTarget as HTMLElement).getBoundingClientRect();
    this.menue = { titel, x: Math.min(r.right, window.innerWidth - 250), y: Math.min(r.bottom + 4, window.innerHeight - 320) };
  }
}

export const musik = new Musikzustand();
