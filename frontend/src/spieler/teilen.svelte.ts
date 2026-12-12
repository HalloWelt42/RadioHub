// Teilen (RAD-171): Zustand des Fensters (am Rechner über der Taste, am Telefon als Blatt) und was gerade teilbar ist.
// Der Link selbst entsteht in lib/teilen.ts; hier nur, was die Oberfläche braucht: offen, Ab und Bis, kopiert.
import { app } from "./app";
import { tonelement } from "./tonelement";
import { ausschnittName, teilLink, stelleOrdnen, stellenzeit, type Teilziel } from "../lib/teilen";
import { AUSSCHNITT_HOECHSTENS_S, type AusschnittFolge, type AusschnittGrenze } from "../lib/podcasts/ausschnitt/quelle";
import { ausschnittquelle } from "$ziel/podcasts";

/** Schritt der Knöpfe an Ab und Bis in Sekunden */
export const SCHRITT_S = 5;
/** Bis liegt beim Öffnen so weit hinter Ab */
const BIS_VORGABE_S = 300;

export const teilen = $state({ offen: false, ab: 0, bis: 0, mitAb: true, mitBis: false, kopiert: false });

// Ausschnitt als Audiodatei (RAD-172): art wählt Link oder Datei. stand: frei (bereit zum Erstellen), laeuft, fertig
// (datei liegt im Speicher des Browsers bereit) oder fehler; grenze sagt, warum es bei dieser Folge nicht geht (vorab
// geprüft beim Öffnen). Jede Änderung an Ab oder Bis verwirft eine fertige Datei.
export const ausschnitt = $state({
  art: "link" as "link" | "audio",
  stand: "frei" as "frei" | "laeuft" | "fertig" | "fehler",
  grenze: null as AusschnittGrenze | null,
  geprueft: false,
  geladen: 0,
  datei: null as File | null,
  adresse: "",
  fehler: "",
  probe: false,
});
let abbruch: AbortController | null = null;
let probeTon: HTMLAudioElement | null = null;

interface Teilbares { folge?: { id?: number; guid?: string; title?: string; duration?: number; file_size?: number; fassung?: string;
  remote_audio_url?: string; audio_url?: string; podcast?: { feed_url?: string; title?: string } | null } | null }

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
  ausschnittVerwerfen();
  Object.assign(ausschnitt, { art: "link", grenze: null, geprueft: false });
  const f = ausschnittFolge();
  if (f) ausschnittquelle.pruefen(f).then((g) => { ausschnitt.grenze = g; ausschnitt.geprueft = true; })
    .catch(() => { ausschnitt.grenze = "server"; ausschnitt.geprueft = true; });
}

const grenze = (s: number) => { const d = folgendauer(); return Math.max(0, d ? Math.min(d, s) : s); };

/** Ab und Bis verschieben oder auf die laufende Stelle setzen; Bis bleibt hinter Ab */
export function abSetzen(s: number | "jetzt"): void {
  teilen.ab = grenze(s === "jetzt" ? jetzt() : s);
  if (teilen.bis <= teilen.ab) teilen.bis = grenze(teilen.ab + SCHRITT_S);
  if (alsDatei()) teilen.bis = Math.min(teilen.bis, teilen.ab + AUSSCHNITT_HOECHSTENS_S);
  geaendert();
}

export function bisSetzen(s: number | "jetzt"): void {
  teilen.bis = Math.max(teilen.ab + 1, grenze(s === "jetzt" ? jetzt() : s));
  if (alsDatei()) teilen.bis = Math.min(teilen.bis, teilen.ab + AUSSCHNITT_HOECHSTENS_S);
  geaendert();
}

function geaendert(): void {
  teilen.kopiert = false;
  if (ausschnitt.stand !== "frei") ausschnittVerwerfen();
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

// ----- Ausschnitt als Audiodatei (RAD-172) -----------------------------------------------------------------------------

const alsDatei = (): boolean => istFolge() && ausschnitt.art === "audio";

/** was die Quelle zum Schneiden von der laufenden Folge braucht; null ohne Folge */
export function ausschnittFolge(): AusschnittFolge | null {
  if (!istFolge()) return null;
  const f = app.currentEpisode as NonNullable<Teilbares["folge"]>;
  return { id: Number(f.id), adresse: f.remote_audio_url || f.audio_url || "", dauer: folgendauer(), groesse: Number(f.file_size) || 0,
           fassung: f.fassung || undefined };
}

/** Link oder Audiodatei; die Datei braucht Bis und bleibt in der Höchstlänge */
export function artWaehlen(art: "link" | "audio"): void {
  if (art === "audio" && ausschnitt.grenze) return;
  ausschnitt.art = art;
  if (art === "audio") {
    teilen.mitAb = true;
    teilen.mitBis = true;
    teilen.bis = Math.min(Math.max(teilen.bis, teilen.ab + 1), teilen.ab + AUSSCHNITT_HOECHSTENS_S);
  }
  ausschnittVerwerfen();
}

/** Wo kein Ausschnitt geht (RAD-174): Ab und Bis im Link einschalten; der Empfänger hört genau diesen Bereich, denn
 *  seine Wiedergabe hält bei Bis an (RAD-173) */
export function bereichWaehlen(): void {
  ausschnitt.art = "link";
  teilen.mitAb = true;
  teilen.mitBis = true;
  if (teilen.bis <= teilen.ab) teilen.bis = grenze(teilen.ab + BIS_VORGABE_S);
  teilen.kopiert = false;
}

/** Länge des Ausschnitts in Sekunden */
export const ausschnittLaenge = (): number => Math.max(0, teilen.bis - teilen.ab);

/** Name der Datei: Podcast - Thema - Zeitabschnitt */
export function ausschnittDateiname(endung: "mp3" | "m4a" = "mp3"): string {
  const f = app.currentEpisode as Teilbares["folge"];
  return ausschnittName(f?.podcast?.title ?? "", f?.title ?? "", teilen.ab, teilen.bis, endung);
}

export async function ausschnittErstellen(): Promise<boolean> {
  const f = ausschnittFolge();
  if (!f || ausschnitt.stand === "laeuft") return false;
  ausschnittVerwerfen();
  abbruch = new AbortController();
  Object.assign(ausschnitt, { stand: "laeuft", geladen: 0, fehler: "" });
  try {
    const a = await ausschnittquelle.schneiden(f, teilen.ab, teilen.bis, (x) => (ausschnitt.geladen = x), abbruch.signal);
    const datei = new File([a.daten], ausschnittDateiname(a.endung), { type: a.daten.type });
    Object.assign(ausschnitt, { stand: "fertig", datei, adresse: URL.createObjectURL(datei) });
    return true;
  } catch (f) {
    if (abbruch?.signal.aborted) return false;
    Object.assign(ausschnitt, { stand: "fehler", fehler: (f as Error).message });
    return false;
  } finally {
    abbruch = null;
  }
}

/** fertige Datei, Lauf und Probe verwerfen (beim Schließen, bei neuer Stelle, beim Wechsel der Art) */
export function ausschnittVerwerfen(): void {
  abbruch?.abort();
  abbruch = null;
  probeAnhalten();
  if (ausschnitt.adresse) URL.revokeObjectURL(ausschnitt.adresse);
  Object.assign(ausschnitt, { stand: "frei", datei: null, adresse: "", geladen: 0, fehler: "" });
}

/** Probehören in einem eigenen Ton; die laufende Wiedergabe hält dafür an */
export function probeSchalten(): void {
  if (ausschnitt.probe) return probeAnhalten();
  if (!ausschnitt.adresse) return;
  tonelement().pause();
  probeTon = new Audio(ausschnitt.adresse);
  probeTon.onended = () => probeAnhalten();
  ausschnitt.probe = true;
  probeTon.play().catch(() => probeAnhalten());
}

function probeAnhalten(): void {
  probeTon?.pause();
  probeTon = null;
  ausschnitt.probe = false;
}

/** fertige Datei aufs Gerät */
export function dateiLaden(): void {
  if (!ausschnitt.datei) return;
  const a = document.createElement("a");
  a.href = ausschnitt.adresse;
  a.download = ausschnitt.datei.name;
  a.click();
}

/** kann das Gerät die fertige Datei über sein Teilen weitergeben (nicht jedes nimmt Dateien) */
export const kannDateiTeilen = (): boolean =>
  !!ausschnitt.datei && typeof navigator !== "undefined" && typeof navigator.canShare === "function" && navigator.canShare({ files: [ausschnitt.datei] });

/** Datei über das Teilen des Geräts, dazu als Text Titel, Abschnitt und der Link zur ganzen Folge. Abgebrochen ist kein
 *  Fehler; lehnt das Gerät Datei und Text zusammen ab, geht die Datei allein, und scheitert auch das, wirft es (die
 *  Oberfläche meldet es), statt still nichts zu tun (RAD-174). */
export async function dateiTeilen(titel: string): Promise<void> {
  if (!ausschnitt.datei) return;
  const text = `${titel} (${stellenzeit(teilen.ab)} - ${stellenzeit(teilen.bis)})\n${teilLink({ ...(teilziel() as Extract<Teilziel, { art: "stelle" }>), ab: teilen.ab, bis: teilen.bis })}`;
  try {
    await navigator.share({ files: [ausschnitt.datei], title: titel, text });
  } catch (f) {
    if (abgebrochen(f)) return;
    try {
      await navigator.share({ files: [ausschnitt.datei] });
    } catch (g) {
      if (!abgebrochen(g)) throw g;
    }
  }
}

const abgebrochen = (f: unknown): boolean => (f as { name?: string })?.name === "AbortError";

if (typeof window !== "undefined") window.addEventListener("pagehide", () => ausschnittVerwerfen());

/** geschätzte Größe des Ausschnitts in Bytes: aus Größe und Dauer der Folge, sonst 128 kbit/s */
export function ausschnittBytes(): number {
  const f = ausschnittFolge();
  const jeSekunde = f && f.groesse && f.dauer ? f.groesse / f.dauer : 16000;
  return ausschnittLaenge() * jeSekunde;
}
