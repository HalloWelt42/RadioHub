// RadioHub weitergeben (RAD-206): die Adresse der Webversion als Link oder QR-Code. Geteilt wird immer die öffentliche
// Seite, nie die gerade offene Adresse. Das Teilen des Geräts geht vor; ohne es landet der Link in der Zwischenablage.
import { BASIC_ADRESSE } from "./ausgabe";

export const SEITE = `${BASIC_ADRESSE}/`;
/** so steht sie unter dem QR-Code: ohne https, kurz genug zum Abtippen */
export const SEITE_KURZ = SEITE.replace(/^https:\/\/|\/$/g, "");

export type Ergebnis = "geteilt" | "abgebrochen" | "kopiert" | "fehler";

export async function linkKopieren(): Promise<Ergebnis> {
  try {
    await navigator.clipboard.writeText(SEITE);
    return "kopiert";
  } catch {
    return "fehler";
  }
}

export async function seiteTeilen(): Promise<Ergebnis> {
  if (typeof navigator.share !== "function") return linkKopieren();
  try {
    await navigator.share({ title: "RadioHub", url: SEITE });
    return "geteilt";
  } catch (f) {
    return (f as Error).name === "AbortError" ? "abgebrochen" : linkKopieren();
  }
}
