// Gemeinsamer Zustand der Musikseite (RAD-182): das offene Titelmenü und ein Zähler, der nach jeder Änderung an der
// Sammlung steigt (gelöscht, zugeordnet, übernommen), damit jede Ansicht ihre Daten neu holt.
import type { Album, ExportQuelle, Titel } from "./quelle";

class Musikzustand {
  /** Suchwort der Musikseite am Rechner; eine Reihe aus den Treffern merkt es sich als Herkunft */
  suche = $state("");
  /** offenes Menü eines Titels und der Knopf, an dem es hängt (Lage im Fenster) */
  menue = $state<{ titel: Titel; anker: DOMRect } | null>(null);
  /** offenes Menü zum Herunterladen (Titel, Album oder Liste) und seine Taste */
  herunterladen = $state<{ quelle: ExportQuelle; id: string; anker: DOMRect } | null>(null);
  /** steigt nach jeder Änderung an der Sammlung */
  fassung = $state(0);
  /** Bild (oder ohne Bild der Name für die Farbe) der offenen Künstler- oder Albumseite, hinter der ganzen Fläche */
  stimmung = $state<{ bild: string | null; name: string } | null>(null);
  /** Titel, der gerade bearbeitet wird (mit dem Album, dessen Platz gemeint ist) */
  bearbeiten = $state<{ titelId: string; albumId: string | null } | null>(null);
  /** Album, dessen Cover gerade groß über der Seite steht */
  grossbild = $state<string | null>(null);
  /** steigt, wenn ein Bild aus dem Netz übernommen ist (gleiche Adresse, neues Bild) */
  bilder = $state(0);
  /** Titel, der gerade gezogen wird (zu einer Liste in der Listenleiste) */
  gezogen = $state<Titel | null>(null);
  /** Album, das gerade gezogen wird: alle seine Titel kommen auf die Liste */
  gezogenesAlbum = $state<Album | null>(null);
  /** Alben der offenen Künstlerseite, wenn sie in enger Ansicht als Reiter der rechten Spalte stehen (sonst null) */
  seitenAlben = $state<Album[] | null>(null);
  /** Partymodus (RAD-182): eine Ebene über der ganzen App (components/party/PartyEbene.svelte), mit Esc oder dem
   *  Kreuz beendet. Offen ist sie nur bis zum Neuladen; ihre Einstellungen merkt sich lib/party/wahl.ts */
  party = $state(false);

  partyUmschalten(): void {
    this.party = !this.party;
  }

  partyBeenden(): void {
    this.party = false;
  }

  geaendert(): void {
    this.fassung++;
  }

  menueOeffnen(titel: Titel, e: MouseEvent): void {
    this.menue = { titel, anker: (e.currentTarget as HTMLElement).getBoundingClientRect() };
  }
}

export const musik = new Musikzustand();
