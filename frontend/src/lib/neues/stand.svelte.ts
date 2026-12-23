// Stand von "Was ist neu" und der Versionen (RAD-199): öffnet das Fenster einmal je neuem Eintrag, bis es bestätigt ist,
// und fragt regelmäßig, ob auf GitHub eine neuere Version liegt.
import { neuesablage } from "$ziel/neues";
import { pruefen } from "../aktualisierung.svelte.js";
import type { Ausgabe } from "../ausgabe";
import type { Lage } from "./ablage";
import { EINTRAEGE, letztePunkte, neuePunkte, type Neuigkeit } from "./eintraege";

const LAGE_ALLE_MS = 6 * 3600 * 1000, NACHSEHEN_MS = 4000;

class Neues {
  /** Punkte im offenen Fenster, null: zu */
  punkte = $state<Neuigkeit[] | null>(null);
  /** von selbst aufgegangen, wartet also auf die Bestätigung */
  vonSelbst = $state(false);
  lage = $state<Lage | null>(null);
  fehler = $state("");
  private uhr: ReturnType<typeof setTimeout> | undefined;

  readonly laeuft = $derived(this.lage?.zustand === "laeuft");
  /** Version, die bereitliegt: Marke an der Taste der Einstellungen, sonst leer */
  readonly wartet = $derived(this.lage?.neu && !this.laeuft ? this.lage.neueste : "");

  starten(ausgabe: Ausgabe): () => void {
    void neuesablage.bestaetigt().then((b) => {
      const punkte = neuePunkte(b, ausgabe);
      if (punkte.length) { this.punkte = punkte; this.vonSelbst = true; }
    }).catch(() => undefined);
    void this.nachsehen();
    const takt = setInterval(() => void this.nachsehen(), LAGE_ALLE_MS);
    return () => { clearInterval(takt); clearTimeout(this.uhr); };
  }

  /** auf Wunsch, jederzeit */
  zeigen(ausgabe: Ausgabe): void {
    this.punkte = letztePunkte(ausgabe);
    this.vonSelbst = false;
    void this.nachsehen();
  }

  schliessen(): void {
    this.punkte = null;
    if (this.vonSelbst) void neuesablage.bestaetigen(EINTRAEGE[0].id).catch(() => undefined);
    this.vonSelbst = false;
  }

  async nachsehen(): Promise<void> {
    clearTimeout(this.uhr);
    const lief = this.laeuft;
    try {
      this.lage = await neuesablage.lage();
      if (lief && !this.laeuft) void pruefen();              // neue Oberfläche da: das Band bietet "Neu laden" an
    } catch { /* startet gerade neu oder kurz weg: gleich noch einmal */ }
    if (this.laeuft) this.uhr = setTimeout(() => void this.nachsehen(), NACHSEHEN_MS);
  }

  async aktualisieren(): Promise<void> {
    this.fehler = "";
    try {
      this.lage = await neuesablage.aktualisieren!();
      void this.nachsehen();
    } catch (f) {
      this.fehler = (f as Error).message;
    }
  }
}

export const neues = new Neues();
