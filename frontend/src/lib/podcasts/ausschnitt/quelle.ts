// Ausschnitt einer Folge als Audiodatei (RAD-172): was die Oberfläche von der Quelle braucht. Basic schneidet im
// Browser (browser.ts), PRO auf dem Pi (backend.ts); die Oberfläche kennt nur diese Schnittstelle.

/** längster Ausschnitt in Sekunden */
export const AUSSCHNITT_HOECHSTENS_S = 600;

/** was die Quelle von der laufenden Folge wissen muss */
export interface AusschnittFolge {
  /** Kennung der Folge in ihrer Quelle */
  id: number;
  /** Adresse der Tondatei beim Anbieter */
  adresse: string;
  /** Länge und Größe aus dem Feed, 0 unbekannt */
  dauer: number;
  groesse: number;
  /** vertonte Fassung, die gerade läuft (nur PRO) */
  fassung?: string;
}

/** warum es hier nicht geht: der Server lässt den Browser den Ton nicht lesen, oder das Format geht nur in PRO */
export type AusschnittGrenze = "server" | "format";

export interface Ausschnitt {
  daten: Blob;
  endung: "mp3" | "m4a";
}

export interface Ausschnittquelle {
  /** vorab, beim Öffnen des Fensters: geht ein Ausschnitt aus dieser Folge? null heißt ja */
  pruefen(f: AusschnittFolge): Promise<AusschnittGrenze | null>;
  /** schneidet ab bis bis (Sekunden); fortschritt bekommt den Anteil 0 bis 1, sobald er sich messen lässt */
  schneiden(f: AusschnittFolge, ab: number, bis: number, fortschritt: (anteil: number) => void, signal?: AbortSignal): Promise<Ausschnitt>;
}

export class AusschnittFehler extends Error {}

/** liest eine Antwort in Stücken und meldet den Anteil an der erwarteten Länge */
export async function mitFortschritt(antwort: Response, erwartet: number, fortschritt: (anteil: number) => void): Promise<Uint8Array<ArrayBuffer>> {
  if (!antwort.body || !erwartet) {
    const alles = new Uint8Array(await antwort.arrayBuffer());
    fortschritt(1);
    return alles;
  }
  const leser = antwort.body.getReader();
  const stuecke: Uint8Array[] = [];
  let gelesen = 0;
  for (;;) {
    const { done, value } = await leser.read();
    if (done) break;
    stuecke.push(value);
    gelesen += value.length;
    fortschritt(Math.min(1, gelesen / erwartet));
  }
  const alles = new Uint8Array(gelesen);
  let o = 0;
  for (const s of stuecke) { alles.set(s, o); o += s.length; }
  fortschritt(1);
  return alles;
}
