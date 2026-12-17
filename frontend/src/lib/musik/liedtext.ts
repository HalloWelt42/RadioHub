// Mitlaufender Liedtext (RAD-182): welche Zeile gerade dran ist. Eine Zeile gilt ab ihrem Beginn, etwas vorgezogen,
// damit man sie liest, bevor sie gesungen wird.
import type { Liedzeile } from "./quelle";

/** so viele Sekunden vor ihrem Beginn wird eine Zeile hervorgehoben */
export const VORLAUF_S = 0.3;

/** Stelle der Zeile, die zur Zeit `s` gehört; vor der ersten -1 */
export function aktuelleZeile(zeilen: Liedzeile[], s: number): number {
  let treffer = -1;
  for (let i = 0; i < zeilen.length; i++) {
    const ab = zeilen[i].ab;
    if (ab === null || ab > s + VORLAUF_S) break;
    treffer = i;
  }
  return treffer;
}
