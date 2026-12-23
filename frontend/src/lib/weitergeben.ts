// Eine Seite weitergeben (RAD-206, RAD-207): ihre öffentliche Adresse als Link oder QR-Code, nie die gerade offene. Das
// Teilen des Geräts geht vor; ohne es landet der Link in der Zwischenablage. Die Silvesterseite übernimmt diese Datei.
export interface Seite {
  name: string;
  adresse: string;
}

export const RADIOHUB: Seite = { name: "RadioHub", adresse: "https://hallowelt42.github.io/RadioHub/" };
export const COUNTDOWN: Seite = { name: "Countdown", adresse: "https://hallowelt42.github.io/Countdown/" };

/** so steht die Adresse unter dem QR-Code: ohne https, kurz genug zum Abtippen */
export const kurz = (s: Seite): string => s.adresse.replace(/^https:\/\/|\/$/g, "");

export type Ergebnis = "geteilt" | "abgebrochen" | "kopiert" | "fehler";

export async function linkKopieren(s: Seite): Promise<Ergebnis> {
  try {
    await navigator.clipboard.writeText(s.adresse);
    return "kopiert";
  } catch {
    return "fehler";
  }
}

export async function seiteTeilen(s: Seite): Promise<Ergebnis> {
  if (typeof navigator.share !== "function") return linkKopieren(s);
  try {
    await navigator.share({ title: s.name, url: s.adresse });
    return "geteilt";
  } catch (f) {
    return (f as Error).name === "AbortError" ? "abgebrochen" : linkKopieren(s);
  }
}
