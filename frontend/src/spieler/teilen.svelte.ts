// Teilen (RAD-171): Zustand des Fensters (am Rechner über der Taste, am Telefon als Blatt) und was gerade teilbar ist.
// Der Link selbst entsteht in lib/teilen.ts; hier nur, was die Oberfläche braucht: offen, Ab und Bis, kopiert.
import { app } from "./app";
import { tonelement } from "./tonelement";
import { teilLink, stelleOrdnen, type Teilziel } from "../lib/teilen";

/** Schritt der Knöpfe an Ab und Bis in Sekunden */
export const SCHRITT_S = 5;
/** Bis liegt beim Öffnen so weit hinter Ab */
const BIS_VORGABE_S = 300;

export const teilen = $state({ offen: false, ab: 0, bis: 0, mitAb: true, mitBis: false, kopiert: false });

interface Teilbares { folge?: { guid?: string; duration?: number; podcast?: { feed_url?: string } | null } | null }

/** Eine Folge ist teilbar, wenn ihre Quelle Feed und guid mitgibt (Folgenwiedergabe) */
export function istFolge(): boolean {
  const f = (app.currentEpisode as Teilbares["folge"]) ?? null;
  return app.playerMode === "podcast" && !!f?.guid && !!f?.podcast?.feed_url;
}

/** Was die Taste gerade teilt: Folge, Sender oder nichts (Aufnahmen bleiben privat) */
export function teilziel(): Teilziel | null {
  if (istFolge()) {
    const f = app.currentEpisode as NonNullable<Teilbares["folge"]>;
    return { art: "stelle", feed: f.podcast!.feed_url!, guid: f.guid!, ab: teilen.mitAb ? teilen.ab : null, bis: teilen.mitAb && teilen.mitBis ? teilen.bis : null };
  }
  if (app.playerMode !== "podcast" && app.playerMode !== "recording" && app.currentStation?.uuid) return { art: "sender", uuid: app.currentStation.uuid };
  return null;
}

export const kannTeilen = (): boolean => teilziel() !== null;
export const link = (): string => { const z = teilziel(); return z ? teilLink(z) : ""; };
/** Länge der Folge in Sekunden, 0 unbekannt */
export const folgendauer = (): number => Number((app.currentEpisode as Teilbares["folge"])?.duration) || tonDauer();
const tonDauer = () => { const d = tonelement().duration; return Number.isFinite(d) ? Math.floor(d) : 0; };
const jetzt = () => Math.floor(tonelement().currentTime || 0);

export function umschalten(): void {
  if (teilen.offen) { teilen.offen = false; return; }
  if (!kannTeilen()) return;
  const ab = jetzt();
  Object.assign(teilen, { ab, bis: grenze(ab + BIS_VORGABE_S), mitAb: istFolge(), mitBis: false, kopiert: false, offen: true });
}

const grenze = (s: number) => { const d = folgendauer(); return Math.max(0, d ? Math.min(d, s) : s); };

/** Ab und Bis verschieben oder auf die laufende Stelle setzen; Bis bleibt hinter Ab */
export function abSetzen(s: number | "jetzt"): void {
  teilen.ab = grenze(s === "jetzt" ? jetzt() : s);
  if (teilen.bis <= teilen.ab) teilen.bis = grenze(teilen.ab + SCHRITT_S);
  teilen.kopiert = false;
}

export function bisSetzen(s: number | "jetzt"): void {
  teilen.bis = Math.max(teilen.ab + 1, grenze(s === "jetzt" ? jetzt() : s));
  teilen.kopiert = false;
}

export function schalten(was: "ab" | "bis"): void {
  if (was === "ab") teilen.mitAb = !teilen.mitAb;
  else if (teilen.mitAb) teilen.mitBis = !teilen.mitBis;
  teilen.kopiert = false;
}

/** Lage des geteilten Abschnitts in der Folge (Anteile 0 bis 1) für den Balken; null ohne bekannte Länge */
export function abschnitt(): { von: number; bis: number } | null {
  const d = folgendauer();
  const z = teilziel();
  if (!d || z?.art !== "stelle") return null;
  const { ab, bis } = stelleOrdnen(z.ab, z.bis);
  return { von: (ab ?? 0) / d, bis: (bis ?? d) / d };
}

export const kannSystemblatt = (): boolean => typeof navigator !== "undefined" && typeof navigator.share === "function";

export async function kopieren(): Promise<boolean> {
  try {
    await navigator.clipboard.writeText(link());
    teilen.kopiert = true;
    return true;
  } catch {
    return false;
  }
}

/** das Teilen des Geräts; abgebrochen ist kein Fehler */
export async function systemblatt(titel: string): Promise<void> {
  try {
    await navigator.share({ title: titel, url: link() });
    teilen.offen = false;
  } catch { /* abgebrochen */ }
}
