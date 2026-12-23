// Ereignisse mit Countdown (RAD-198), reine Rechnung ohne Uhr und Browser: wann ein Ereignis das nächste Mal ist, wie
// weit es bis dahin ist und welches gerade gezeigt wird. Datum und Uhrzeit gelten in der Zeit des Geräts.

export const SILVESTER = "silvester";
export const SYMBOLE = ["fa-star", "fa-cake-candles", "fa-heart", "fa-champagne-glasses", "fa-plane", "fa-tree", "fa-music", "fa-futbol"] as const;
export const VORLAUF_TAGE = [1, 7, 14, 30, 90, 366] as const;
export const EINBLENDEN_MS = 5 * 60_000;   // ab hier öffnet sich die große Ansicht von selbst
export const ENDSPURT_MS = 60_000;         // die letzte Minute: wurde sie vorher geschlossen, öffnet sie sich hier noch einmal
export const FEIER_MS = 60_000;            // so lange wird danach mindestens gefeiert
const TAG_MS = 86_400_000;

export interface EreignisEntwurf {
  /** leer nur bei Silvester: sein Name kommt aus der Sprache */
  name: string;
  /** JJJJ-MM-TT */
  datum: string;
  /** HH:MM */
  zeit: string;
  jaehrlich: boolean;
  symbol: string;
  /** so viele Tage vorher erscheint der Countdown */
  vorlauf_tage: number;
  aktiv: boolean;
}
export interface Ereignis extends EreignisEntwurf { id: string }

export interface Countdown {
  ereignis: Ereignis;
  /** Zeitpunkt in ms */
  ziel: number;
  /** ms bis dahin, nach dem Zeitpunkt negativ */
  rest: number;
}

function zeitpunkt(jahr: number, monat: number, tag: number, zeit: string): number {
  const [h, m] = zeit.split(":").map(Number);
  const letzter = new Date(jahr, monat, 0).getDate();              // 29. Februar: in anderen Jahren der 28.
  return new Date(jahr, monat - 1, Math.min(tag, letzter), h, m).getTime();
}

/** nächster Zeitpunkt; ein laufendes Feiern gehört noch zum alten, ein vergangenes einmaliges Ereignis hat keinen */
export function naechster(e: Pick<EreignisEntwurf, "datum" | "zeit" | "jaehrlich">, jetzt: number, feierMs = FEIER_MS): number | null {
  const [jahr, monat, tag] = e.datum.split("-").map(Number);
  if (!jahr || !monat || !tag) return null;
  if (!e.jaehrlich) {
    const z = zeitpunkt(jahr, monat, tag, e.zeit);
    return z + feierMs > jetzt ? z : null;
  }
  const heuer = new Date(jetzt).getFullYear();
  for (const j of [heuer, heuer + 1]) {
    const z = zeitpunkt(j, monat, tag, e.zeit);
    if (z + feierMs > jetzt) return z;
  }
  return null;
}

/** das nächste eingeschaltete Ereignis, dessen Vorlauf schon begonnen hat; ein langes Feiern macht Platz, sobald das
 *  folgende Ereignis sich einblendet */
export function aktueller(liste: readonly Ereignis[], jetzt: number, feierMs = FEIER_MS): Countdown | null {
  const faellig: Countdown[] = [];
  for (const ereignis of liste) {
    const ziel = ereignis.aktiv ? naechster(ereignis, jetzt, feierMs) : null;
    if (ziel !== null && ziel - jetzt <= ereignis.vorlauf_tage * TAG_MS) faellig.push({ ereignis, ziel, rest: ziel - jetzt });
  }
  faellig.sort((a, b) => a.ziel - b.ziel);
  let i = 0;
  while (faellig[i]?.rest <= 0 && faellig[i + 1]?.rest <= EINBLENDEN_MS && faellig[i + 1].ziel > faellig[i].ziel) i++;
  return faellig[i] ?? null;
}

/** wie dringend: 0 noch nicht, 1 ab dem Einblenden, 2 ab der letzten Minute. Schließen gilt nur bis zur nächsten Stufe */
export const stufe = (rest: number): 0 | 1 | 2 => (rest <= ENDSPURT_MS ? 2 : rest <= EINBLENDEN_MS ? 1 : 0);

export interface Stellen { tage: number; stunden: number; minuten: number; sekunden: number }

/** Rest in Stellen; aufgerundet, damit die Null genau im Zeitpunkt erscheint */
export function stellen(rest: number): Stellen {
  const s = Math.max(0, Math.ceil(rest / 1000));
  return { tage: Math.floor(s / 86400), stunden: Math.floor(s / 3600) % 24, minuten: Math.floor(s / 60) % 60, sekunden: s % 60 };
}

export const zwei = (n: number) => String(n).padStart(2, "0");

/** "05:12:09" am letzten Tag */
export function uhr(rest: number): string {
  const s = stellen(rest);
  return `${zwei(s.tage * 24 + s.stunden)}:${zwei(s.minuten)}:${zwei(s.sekunden)}`;
}
