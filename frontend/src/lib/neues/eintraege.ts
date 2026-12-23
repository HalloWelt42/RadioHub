// Was neu ist (RAD-199): je Ausspielung mit sichtbaren Neuerungen ein Eintrag, der neueste zuerst, höchstens fünf kurze
// Punkte. Texte in lib/locales/neues (p_<text>). Wer einen Eintrag bestätigt hat, sieht das Fenster erst beim nächsten
// wieder; ältere Einträge fallen weg, sobald niemand sie mehr braucht.

export interface Neuigkeit {
  symbol: string;
  text: string;
  /** nur in dieser Ausgabe, ohne Angabe in beiden */
  nur?: "pro" | "basic";
}
export interface Eintrag {
  /** Tag der Ausspielung, zugleich die Kennung; die zweite am selben Tag mit .2 */
  id: string;
  punkte: readonly Neuigkeit[];
}

export const EINTRAEGE: readonly Eintrag[] = [
  { id: "2026-12-23.3", punkte: [
    { symbol: "fa-qrcode", text: "teilen", nur: "basic" },
    { symbol: "fa-music", text: "fokus", nur: "pro" },
  ] },
  { id: "2026-12-23.2", punkte: [
    { symbol: "fa-champagne-glasses", text: "show" },
  ] },
  { id: "2026-12-23", punkte: [
    { symbol: "fa-champagne-glasses", text: "silvester" },
    { symbol: "fa-music", text: "party", nur: "pro" },
    { symbol: "fa-gauge-high", text: "schneller", nur: "pro" },
    { symbol: "fa-rotate", text: "updates", nur: "pro" },
  ] },
];

const HOECHSTENS = 6;

/** Punkte aller Einträge nach dem zuletzt bestätigten; ohne Bestätigung nur die des neuesten */
export function neuePunkte(bestaetigt: string | null, ausgabe: "pro" | "basic", eintraege: readonly Eintrag[] = EINTRAEGE): Neuigkeit[] {
  const offen = bestaetigt === null ? eintraege.slice(0, 1) : eintraege.filter((e) => e.id > bestaetigt);
  return offen.flatMap((e) => e.punkte).filter((p) => !p.nur || p.nur === ausgabe).slice(0, HOECHSTENS);
}

/** zum Nachlesen: immer der neueste Eintrag */
export const letztePunkte = (ausgabe: "pro" | "basic", eintraege: readonly Eintrag[] = EINTRAEGE): Neuigkeit[] => neuePunkte(null, ausgabe, eintraege);
