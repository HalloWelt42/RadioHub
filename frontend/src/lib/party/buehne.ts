// Die Bühne des Partymodus (RAD-182): wählt den Zeichner, der auf diesem Rechner läuft.
// Regelfall ist die Lichtbühne auf der Grafikkarte (licht/, WebGPU). Bietet der Browser das nicht, malt die flache
// Bühne (flach/). Geladen wird immer nur der gebrauchte Zeichner.
import type { Klangquelle } from "./klangabgriff";
import type { Regie } from "./regie";

export interface Zeichner {
  readonly art: "licht" | "flach";
  /** malt ein Bild; die Regie ist schon einen Schritt weiter */
  zeichnen(t: number, dt: number): void;
  groesse(): void;
  frei(): void;
}

export interface BuehnenRahmen {
  /** Stelle im laufenden Titel, 0 bis 1 */
  stelle: () => number;
  /** die Grafikkarte ist weg (Ruhezustand, Treiber): die Bühne muss mit neuer Leinwand neu aufgebaut werden */
  beiVerlust: () => void;
  beiFehler: (effekt: string, fehler: unknown) => void;
}

export async function zeichnerLaden(leinwand: HTMLCanvasElement, regie: Regie, quelle: Klangquelle, rahmen: BuehnenRahmen, nurFlach = false): Promise<Zeichner> {
  if (!nurFlach && "gpu" in navigator) {
    const { lichtbuehne } = await import("./licht/lichtbuehne.js");
    const licht = await lichtbuehne(leinwand, regie, quelle, rahmen);
    if (licht) return licht;
  }
  const { flacheBuehne } = await import("./flach/flachebuehne.js");
  return flacheBuehne(leinwand, regie, quelle);
}
