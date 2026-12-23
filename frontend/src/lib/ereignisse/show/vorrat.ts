// Vorrat der Silvestershow (RAD-201): Klänge laden und entpacken, das Feuerwerk auf der Grafikkarte einmal übersetzen.
// Läuft vor dem ersten Start, mit gemeldetem Fortschritt; danach beginnt die Show ohne Wartezeit.
import { Kern } from "../../party/licht/kern.js";
import { feuerwerk } from "./feuerwerk-licht.js";

export type Schlag = "kurz" | "tief" | "rollend" | "gross";
export type Klang = Schlag | "heuler" | "start";

const ADRESSEN = Object.entries(import.meta.glob<string>("./klang/*.mp3", { eager: true, query: "?url", import: "default" }));
/** so viel zählt das Feuerwerk im Fortschritt gegen einen Klang */
const ANTEIL_LICHT = 5;
const RATE = 48000;

/** was schon da ist; fehlt ein Klang, bleibt es an dieser Stelle still */
export const klaenge: Record<Klang, AudioBuffer[]> = { kurz: [], tief: [], rollend: [], gross: [], heuler: [], start: [] };

async function klangLaden(pfad: string, adresse: string, ton: OfflineAudioContext): Promise<void> {
  const art = /(kurz|tief|rollend|gross|heuler|start)/.exec(pfad)![1] as Klang, antwort = await fetch(adresse);
  if (antwort.ok) klaenge[art].push(await ton.decodeAudioData(await antwort.arrayBuffer()));
}

/** einmal bauen und wieder freigeben: der Browser behält die übersetzten Programme */
async function lichtVorbereiten(): Promise<void> {
  const kern = await Kern.neu(document.createElement("canvas"));
  if (!kern) return;
  try { kern.groesse(64, 36); await feuerwerk.bauen(kern); } finally { kern.frei(); }
}

let lauf: Promise<void> | null = null;
const hoerer = new Set<(anteil: number) => void>();
let anteil = 0;

/** lädt höchstens einmal; `melden` bekommt den Fortschritt von 0 bis 1 */
export function vorratLaden(melden?: (anteil: number) => void): Promise<void> {
  if (melden) { hoerer.add(melden); melden(anteil); }
  lauf ??= (async () => {
    // ein eigener, nie gespielter Tonkontext: Entpacken geht so ohne Bedienung
    const ton = new OfflineAudioContext(2, 1, RATE), ganz = ADRESSEN.length + ANTEIL_LICHT;
    let fertig = 0;
    const weiter = (n: number) => () => { fertig += n; anteil = fertig / ganz; hoerer.forEach((h) => h(anteil)); };
    await Promise.all([
      ...ADRESSEN.map(([pfad, adresse]) => klangLaden(pfad, adresse, ton).catch(() => undefined).then(weiter(1))),
      lichtVorbereiten().catch(() => undefined).then(weiter(ANTEIL_LICHT)),
    ]);
  })();
  return lauf.finally(() => { if (melden) hoerer.delete(melden); });
}
