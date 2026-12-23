// Wo eine Spielreihe der Musik begann (RAD-182, RAD-205): dorthin führt der Fokus zurück, für jeden Titel der Reihe
// dieselbe Seite. Eine Übersicht merkt dazu ihr Suchwort, damit dieselben Treffer wieder dastehen.
const SEITE = /^\/musik\/(album|listen|kuenstler)\/[^/]+$/;
const UEBERSICHT = /^\/musik(\/listen)?$/;

/** Die laufende Zeile auf der gezeigten Musikseite; steht sie da, bleibt der Fokus auf der Seite und rollt nur hin */
export const LAUFENDE_ZEILE = ".mu-flaeche .spielt";

export interface Herkunft { quellePfad: string; quelleSuche?: string }

/** null: keine Seite, auf der eine Reihe beginnen kann */
export function herkunft(pfad: string, suche = ""): Herkunft | null {
  if (SEITE.test(pfad)) return { quellePfad: pfad };
  return UEBERSICHT.test(pfad) ? { quellePfad: pfad, quelleSuche: suche.trim() } : null;
}

/** So lange sucht ein Sprung zur laufenden Zeile, bis die Seite gezeichnet ist; danach gilt er als erledigt */
export const SPRUNG_GILT_MS = 4000;

/** Steht ein frischer Sprung zu einem Musiktitel an? Ein alter wirkt nicht noch einmal, wenn später eine Liste aufgeht */
export const springt = (sprung: { type: string; ts: number } | null, jetzt = Date.now()): boolean =>
  sprung?.type === "musik" && jetzt < sprung.ts + SPRUNG_GILT_MS;

/** Folgt der Fokus einem Titelwechsel? Eine neu gestartete Reihe zeigt er immer; läuft sie weiter, nur auf ihrer Seite:
 *  wer inzwischen in einer anderen Liste blättert, bleibt dort (RAD-205) */
export const folgt = (neuGestartet: boolean, offen: string, quellePfad: string | undefined): boolean => neuGestartet || offen === quellePfad;

/** Ausschnitt einer langen Liste: so viele Zeilen stehen vor der angesprungenen */
const DAVOR = 50;

/** Ausschnitt, der die Stelle zeigt; liegt sie schon darin, bleibt er */
export function ausschnittMit(stelle: number, von: number, bis: number, stueck: number): { von: number; bis: number } {
  if (stelle < 0 || (stelle >= von && stelle < bis)) return { von, bis };
  const neu = Math.max(0, stelle - DAVOR);
  return { von: neu, bis: neu + stueck };
}
