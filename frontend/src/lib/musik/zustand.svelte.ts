// Gemeinsamer Zustand der Musikseite (RAD-182): das offene Titelmenü und ein Zähler, der nach jeder Änderung an der
// Sammlung steigt (gelöscht, zugeordnet, übernommen), damit jede Ansicht ihre Daten neu holt.
import type { Album, Titel } from "./quelle";

class Musikzustand {
  /** offenes Menü eines Titels und der Knopf, an dem es hängt (Lage im Fenster) */
  menue = $state<{ titel: Titel; anker: DOMRect; inListe: boolean } | null>(null);
  /** steigt nach jeder Änderung an der Sammlung */
  fassung = $state(0);
  /** Titel, der gerade gezogen wird (zu einer Liste in der Listenleiste) */
  gezogen = $state<Titel | null>(null);
  /** Album, das gerade gezogen wird: alle seine Titel kommen auf die Liste */
  gezogenesAlbum = $state<Album | null>(null);

  geaendert(): void {
    this.fassung++;
  }

  /** inListe: in einer eigenen Liste geht das Herausnehmen über das X, das Menü löscht dort nichts */
  menueOeffnen(titel: Titel, e: MouseEvent, inListe = false): void {
    this.menue = { titel, anker: (e.currentTarget as HTMLElement).getBoundingClientRect(), inListe };
  }
}

export const musik = new Musikzustand();
