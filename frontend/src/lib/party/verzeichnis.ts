// Verzeichnis des Partymodus (RAD-182): Effekte, Modi, Farbwelten und Stärken. Die eine Stelle für Leiste, Regie und
// beide Bühnen; die Reihenfolge ist die der gespeicherten Wahl, Neues kommt deshalb ans Ende.

export type Gruppe = "chill" | "effekt";
export type Rgb = [number, number, number];

export interface Effekt {
  id: string;
  gruppe: Gruppe;
  /** Symbol der Taste, ohne Vorsilbe */
  symbol: string;
  /** hat feste Farben, die Farbwelt wirkt nicht */
  eigeneFarben?: boolean;
}

export const EFFEKTE: readonly Effekt[] = [
  { id: "kreuzlicht", gruppe: "effekt", symbol: "lightbulb" },
  { id: "lauflicht", gruppe: "effekt", symbol: "bars-staggered" },
  { id: "laserfaecher", gruppe: "effekt", symbol: "burst" },
  { id: "spiegelkugel", gruppe: "effekt", symbol: "globe" },
  { id: "spektrum", gruppe: "effekt", symbol: "chart-simple" },
  { id: "farbnebel", gruppe: "chill", symbol: "cloud" },
  { id: "cover", gruppe: "chill", symbol: "compact-disc" },
  { id: "funken", gruppe: "effekt", symbol: "star" },
  { id: "kaninchenbau", gruppe: "effekt", symbol: "bullseye" },
  { id: "strudel", gruppe: "effekt", symbol: "hurricane" },
  { id: "lasertunnel", gruppe: "effekt", symbol: "circle-dot" },
  { id: "lagerfeuer", gruppe: "chill", symbol: "fire", eigeneFarben: true },
  { id: "lavalampen", gruppe: "chill", symbol: "flask" },
  { id: "polarlicht", gruppe: "chill", symbol: "wand-magic-sparkles", eigeneFarben: true },
  { id: "wasserlicht", gruppe: "chill", symbol: "water" },
  { id: "sternenhimmel", gruppe: "chill", symbol: "meteor", eigeneFarben: true },
];

const nummern = (gruppe: Gruppe): number[] => EFFEKTE.flatMap((e, i) => (e.gruppe === gruppe ? [i] : []));
/** Nummern der Effekte je Modus, in der Reihenfolge der Tasten */
export const GRUPPEN: Readonly<Record<Gruppe, readonly number[]>> = { chill: nummern("chill"), effekt: nummern("effekt") };

export const PALETTEN: readonly { id: string; farben: readonly string[] | null }[] = [
  { id: "buehne", farben: ["#ff2bd6", "#00dcff", "#ff9900", "#8f3cff"] },
  { id: "club", farben: ["#0066ff", "#8f3cff", "#00dcff", "#ff2bd6"] },
  { id: "glut", farben: ["#ff1a0d", "#ff9900", "#ff5a00", "#ff2b6a"] },
  { id: "wald", farben: ["#00d23c", "#00dcff", "#7cff00", "#0066ff"] },
  { id: "cover", farben: null },          // aus dem Cover des laufenden Titels
];

export const STAERKE: readonly { id: string; k: number }[] = [{ id: "ruhig", k: .55 }, { id: "mittel", k: .8 }, { id: "voll", k: 1 }];
