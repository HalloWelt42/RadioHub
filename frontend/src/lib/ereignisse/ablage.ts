// Woher die Ereignisse kommen (RAD-198): PRO aus dem Backend für alle Geräte (ablage-backend.ts),
// Basic aus dem Speicher des Browsers.
import type { Speicher } from "../radio/statisch/speicher";
import { SILVESTER, type Ereignis, type EreignisEntwurf } from "./rechnen";

export interface Ereignisablage {
  liste(): Promise<Ereignis[]>;
  /** ohne id: neu */
  speichern(e: EreignisEntwurf, id?: string): Promise<Ereignis>;
  loeschen(id: string): Promise<void>;
}

const SCHLUESSEL = "radiohub_ereignisse";
/** wie die Datenbankstufe im Backend */
export const SILVESTER_VORGABE: Ereignis = {
  id: SILVESTER, name: "", datum: "2027-01-01", zeit: "00:00", jaehrlich: true, symbol: "fa-champagne-glasses", vorlauf_tage: 14, aktiv: true,
};

export class BrowserEreignisablage implements Ereignisablage {
  constructor(private readonly speicher: Speicher, private readonly neueKennung: () => string = () => crypto.randomUUID()) {}

  private alle(): Ereignis[] {
    try {
      const roh = JSON.parse(this.speicher.lesen(SCHLUESSEL) ?? "[]") as Ereignis[];
      return roh.some((e) => e.id === SILVESTER) ? roh : [SILVESTER_VORGABE, ...roh];
    } catch {
      return [SILVESTER_VORGABE];
    }
  }

  private ablegen(liste: Ereignis[]): void {
    this.speicher.schreiben(SCHLUESSEL, JSON.stringify(liste));
  }

  async liste(): Promise<Ereignis[]> {
    return this.alle().sort((a, b) => `${a.datum} ${a.zeit}`.localeCompare(`${b.datum} ${b.zeit}`));
  }

  async speichern(e: EreignisEntwurf, id?: string): Promise<Ereignis> {
    const alle = this.alle();
    const neu: Ereignis = id === SILVESTER ? { ...SILVESTER_VORGABE, vorlauf_tage: e.vorlauf_tage, aktiv: e.aktiv }
      : { ...e, name: e.name.trim().replace(/\s+/g, " ").slice(0, 60), id: id ?? this.neueKennung() };
    this.ablegen([...alle.filter((x) => x.id !== neu.id), neu]);
    return neu;
  }

  async loeschen(id: string): Promise<void> {
    if (id !== SILVESTER) this.ablegen(this.alle().filter((x) => x.id !== id));
  }
}
