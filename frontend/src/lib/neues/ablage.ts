// Woher Bestätigung, Sterne und Versionen kommen (RAD-199): PRO aus dem Backend (ablage-backend.ts, eine Bestätigung gilt
// für alle Geräte), Basic aus dem Browser und aus daten/sterne.json der eigenen Seite (schreibt der Bau der Webversion).
import { EINTRAEGE } from "./eintraege";
import type { Speicher } from "../radio/statisch/speicher";

export interface Lage {
  version: string;
  neueste: string;
  /** auf GitHub liegt eine neuere Version */
  neu: boolean;
  sterne: number | null;
  /** auf dem Server ist der Helfer eingerichtet, der aktualisiert */
  helfer: boolean;
  /** neue Versionen bringt hier das Ausrollen, den Helfer braucht es nicht */
  ausgerollt?: boolean;
  zustand: "bereit" | "laeuft" | "fehler";
  meldung: string;
}

export interface Neuesablage {
  /** zuletzt bestätigter Eintrag, null: noch keiner */
  bestaetigt(): Promise<string | null>;
  bestaetigen(id: string): Promise<void>;
  lage(): Promise<Lage>;
  /** nur mit Helfer */
  aktualisieren?(): Promise<Lage>;
}

const SCHLUESSEL = "radiohub_neues_bestaetigt";

export class BrowserNeuesablage implements Neuesablage {
  constructor(private readonly speicher: Speicher, private readonly version: string, private readonly adresse: string, private readonly schonDa = true,
              private readonly holen: (adresse: string) => Promise<Response> = (a) => fetch(a)) {}

  async bestaetigt(): Promise<string | null> {
    const wert = this.speicher.lesen(SCHLUESSEL);
    if (wert !== null || this.schonDa) return wert;
    await this.bestaetigen(EINTRAEGE[0].id);
    return EINTRAEGE[0].id;
  }

  async bestaetigen(id: string): Promise<void> {
    this.speicher.schreiben(SCHLUESSEL, id);
  }

  private async sterne(): Promise<number | null> {
    try {
      const antwort = await this.holen(this.adresse);
      const n = antwort.ok ? (await antwort.json()).sterne : null;
      return Number.isInteger(n) ? n : null;
    } catch {
      return null;
    }
  }

  /** Basic kommt immer in der neuesten Version von der Seite; neu laden regelt lib/aktualisierung */
  async lage(): Promise<Lage> {
    return { version: this.version, neueste: this.version, neu: false, sterne: await this.sterne(), helfer: false, zustand: "bereit", meldung: "" };
  }
}
