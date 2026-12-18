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

/** Grenzen prüfen, sobald die Bühne die Zahl der Effekte und Paletten kennt (falls sich die Zahl geändert hat) */
export function wahlPruefen(w: PartyWahl, effekte: number, paletten: number): void {
  const ok = (i: unknown, n: number) => Number.isInteger(i) && (i as number) >= 0 && (i as number) < n;
  if (!ok(w.effekt, effekte)) w.effekt = VORGABE.effekt;
  if (!ok(w.zuletzt.chill, effekte)) w.zuletzt.chill = VORGABE.zuletzt.chill;
  if (!ok(w.zuletzt.effekt, effekte)) w.zuletzt.effekt = VORGABE.zuletzt.effekt;
  if (!ok(w.palette, paletten)) w.palette = 0;
  if (!ok(w.staerke, 3)) w.staerke = 2;
  if (w.gruppe !== "chill" && w.gruppe !== "effekt") w.gruppe = "chill";
}

export function wahlSpeichern(w: PartyWahl): void {
  const { gruppe, zuletzt, effekt, palette, staerke, blitz, automatik, taktwahl } = w;
  localStorage.setItem(SCHLUESSEL, JSON.stringify({ gruppe, zuletzt, effekt, palette, staerke, blitz, automatik, taktwahl }));
}
