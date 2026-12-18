// Gespeicherte Wahl des Partymodus (RAD-182): Modus, letzter Effekt je Modus, Farben, Stärke, Blitz, Automatik und
// Modus aus dem Takt. Eine Wahrheit im Browser, die Bühne liest und ändert sie, die Ebene speichert sie.

export interface PartyWahl {
  gruppe: "chill" | "effekt";
  zuletzt: { chill: number; effekt: number };
  effekt: number;
  palette: number;
  staerke: number;
  blitz: boolean;
  automatik: boolean;
  /** Modus aus dem Takt: schnelle Titel Effekt-Modus, ruhige Chill-Modus, bis zum nächsten Titel */
  taktwahl: boolean;
}

const SCHLUESSEL = "radiohub_party_wahl";

/** Vorgabe: Chill mit Farbnebel (Index 5), Effekt mit Kreuzlicht (0), Bühnenfarben, volle Stärke, Modus aus dem Takt an */
const VORGABE: PartyWahl = { gruppe: "chill", zuletzt: { chill: 5, effekt: 0 }, effekt: 5, palette: 0, staerke: 2, blitz: false, automatik: false, taktwahl: true };

export function wahlLaden(): PartyWahl {
  let w: PartyWahl = structuredClone(VORGABE);
  try {
    const roh = JSON.parse(localStorage.getItem(SCHLUESSEL) ?? "null");
    if (roh && typeof roh === "object") w = { ...w, ...roh, zuletzt: { ...w.zuletzt, ...(roh.zuletzt ?? {}) } };
  } catch { /* unlesbar: Vorgabe */ }
  return w;
}

/** Prüfen, sobald die Bühne ihre Effekte kennt: jede gemerkte Nummer muss es geben und zu ihrem Modus gehören. Kommen
 *  Effekte dazu, verschieben sich die Nummern; was dann nicht mehr passt, fällt auf die Vorgabe des Modus zurück.
 *  @param gruppen Modus je Effekt, in der Reihenfolge der Bühne */
export function wahlPruefen(w: PartyWahl, gruppen: readonly string[], paletten: number): void {
  const ok = (i: unknown, n: number) => Number.isInteger(i) && (i as number) >= 0 && (i as number) < n;
  const passt = (i: unknown, gruppe: string) => ok(i, gruppen.length) && gruppen[i as number] === gruppe;
  if (w.gruppe !== "chill" && w.gruppe !== "effekt") w.gruppe = "chill";
  if (!passt(w.zuletzt.chill, "chill")) w.zuletzt.chill = VORGABE.zuletzt.chill;
  if (!passt(w.zuletzt.effekt, "effekt")) w.zuletzt.effekt = VORGABE.zuletzt.effekt;
  if (!passt(w.effekt, w.gruppe)) w.effekt = w.zuletzt[w.gruppe];
  if (!ok(w.palette, paletten)) w.palette = 0;
  if (!ok(w.staerke, 3)) w.staerke = 2;
}

export function wahlSpeichern(w: PartyWahl): void {
  const { gruppe, zuletzt, effekt, palette, staerke, blitz, automatik, taktwahl } = w;
  localStorage.setItem(SCHLUESSEL, JSON.stringify({ gruppe, zuletzt, effekt, palette, staerke, blitz, automatik, taktwahl }));
}
