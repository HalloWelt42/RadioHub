// Gemerkte Stelle einer Folge (RAD-158, RAD-162): eine Regel für Anzeige und Wiedergabe. "Gehört" ist nur ein
// Merkzeichen und lässt die Stelle stehen, damit man immer dort weiterhören kann; erst wer die Folge bis zum Ende hört,
// beginnt beim nächsten Mal von vorn. So nah am Ende gilt eine Stelle als Ende.
export const ENDE_REST_S = 10;

/** Liegt die Stelle am Ende der Folge (ohne bekannte Dauer: nie)? */
export function amEnde(stelle: number, dauer: number): boolean {
  return dauer > 0 && stelle >= dauer - ENDE_REST_S;
}

/** Gibt es eine Stelle zum Weiterhören? */
export function weiterhoerbar(stelle: number, dauer: number): boolean {
  return stelle > 0 && !amEnde(stelle, dauer);
}
