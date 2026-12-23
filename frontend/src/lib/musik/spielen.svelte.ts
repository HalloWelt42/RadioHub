// Musik über die Kanzel (RAD-182): Titel werden Einträge der Spielreihe wie die Titel einer Aufnahme (dieselbe Engine,
// Weiter, Zurück, Spulen), gekennzeichnet mit source "musik". Gezählt wird jeder Titel, der zu spielen beginnt, auch der
// nächste der Reihe; darauf bauen "zuletzt gehört" und "oft gespielt".
import { appState, actions } from "../store.svelte.js";
import { t } from "../i18n.svelte.js";
import type { Spieleintrag } from "../aufnahmen/spielreihe";
import { musikquelle, type Fassung, type Titel } from "./quelle";
import { herkunft, type Herkunft } from "./herkunft";
import { musik } from "./zustand.svelte";
import * as engine from "../playerEngine.js";

const PRAEFIX = "musik:";
/** Probehören einer bestimmten Fassung (Aufräumen): zählt nicht als gespielter Titel */
const PRAEFIX_FASSUNG = "musikfassung:";

function eintrag(x: Titel, woher: Herkunft | null): Spieleintrag {
  return { path: PRAEFIX + x.id, name: x.titel, station_name: x.kuenstler, duration: x.dauer_s, playUrl: musikquelle.ton(x.id), source: "musik",
    ...(woher ?? { quellePfad: `/musik/kuenstler/${x.kuenstler_id}` }), album_id: x.album_id ?? null,
    bild: x.album_id ? musikquelle.albumBild(x.album_id) : null };
}

/** Die zuletzt gestartete Reihe in der Folge ihrer Seite: Listen, die sich durchs Hören ändern, zeigen sie, solange sie läuft */
let gestartet = $state.raw<{ pfad: string; titel: Titel[] } | null>(null);

let starts = 0;
/** steigt mit jeder hier gestarteten Reihe; unterscheidet einen Start vom Weiterlaufen zum nächsten Titel */
export const startzahl = (): number => starts;

/** Steht in der Kanzel gerade eine Reihe, die auf der Seite `pfad` begann? */
export const gestartetAuf = (pfad: string): boolean =>
  appState.playerMode === "recording" && gestartet?.pfad === pfad && (appState.currentRecording as Spieleintrag | null)?.quellePfad === pfad;

/** Titel der gestarteten Reihe, wie sie beim Start dastanden; was die Liste noch kennt, mit ihrem frischen Stand */
export function gestarteteFolge(jetzt: Titel[]): Titel[] {
  const frisch = new Map(jetzt.map((x) => [x.id, x]));
  return (gestartet?.titel ?? []).map((x) => frisch.get(x.id) ?? x);
}

/** Änderung an einem Titel der gestarteten Reihe nachziehen (Favorit), sie kommt nicht mehr frisch vom Server */
export function gestarteteAendern(id: string, neu: Partial<Titel>): void {
  if (gestartet) gestartet = { ...gestartet, titel: gestartet.titel.map((x) => (x.id === id ? { ...x, ...neu } : x)) };
}

/** Spielreihe, die ein anderes Gerät hergegeben hat (Übergabe, RAD-182): Ton-Adressen gelten je Gerät und entstehen hier neu */
export function reiheUebernehmen(titel: Record<string, unknown>[], aktuell: number, stelle: number): void {
  const reihe: Spieleintrag[] = titel.map((v) => {
    const e = v as unknown as Spieleintrag;
    return { ...e, source: "musik", playUrl: musikquelle.ton(e.path.slice(PRAEFIX.length)), bild: e.album_id ? musikquelle.albumBild(e.album_id) : null };
  });
  if (!reihe.length) return;
  appState.recordingPlaylist = reihe;
  void engine.playRecording(reihe[Math.min(Math.max(0, aktuell), reihe.length - 1)], stelle);
}

/** Kennung des Titels, der gerade in der Kanzel steht (spielt oder pausiert), sonst null */
export function laufenderTitel(): string | null {
  const r = appState.currentRecording as Spieleintrag | null;
  return laeuft(r) && r!.path.startsWith(PRAEFIX) ? r!.path.slice(PRAEFIX.length) : null;
}

const laeuft = (r: Spieleintrag | null) => appState.playerMode === "recording" && (appState.isPlaying || appState.isPaused) && r?.source === "musik";

/** Kennung der Fassung, die gerade zum Probehören in der Kanzel steht, sonst null */
export function laufendeFassung(): string | null {
  const r = appState.currentRecording as Spieleintrag | null;
  return laeuft(r) && r!.path.startsWith(PRAEFIX_FASSUNG) ? r!.path.slice(PRAEFIX_FASSUNG.length) : null;
}

/** Fassungen eines Titels zum Vergleichen (Nutzer 18.12.2026: "in jede reinhören"): alle in die Spielreihe, ab `start`;
 *  Weiter springt zur nächsten Fassung. Läuft `start` schon, hält er an. */
export function fassungenProbehoeren(x: Titel, fassungen: Fassung[], start: Fassung, guete: (f: Fassung) => string): void {
  if (appState.isRecording) { actions.showToast(t("musik.erstAufnahmeBeenden"), "error"); return; }
  if (laufendeFassung() === start.id) { actions.stop(); return; }
  const liste: Spieleintrag[] = fassungen.map((f) => ({
    path: PRAEFIX_FASSUNG + f.id, name: f.zusatz ? `${x.titel} (${f.zusatz})` : x.titel, station_name: `${x.kuenstler} · ${guete(f)}`,
    duration: f.dauer_s, playUrl: musikquelle.fassungTon(f.id), source: "musik", quellePfad: "/musik/aufraeumen",
    album_id: x.album_id ?? null, bild: x.album_id ? musikquelle.albumBild(x.album_id) : null }));
  appState.recordingPlaylist = liste;
  void actions.playRecording(liste[fassungen.indexOf(start)] ?? liste[0]);
}

/** Reihe abspielen, ab `start` (ohne: ab dem ersten); läuft der Titel schon, hält er an. `seite`: wohin der Fokus führt,
 *  wenn die Reihe nicht zur offenen Seite gehört (die Taste Zufall füllt ihre eigene Liste) */
export function spielen(reihe: Titel[], start?: Titel, mischen = false, seite = location.pathname): void {
  if (!reihe.length) return;
  if (appState.isRecording) { actions.showToast(t("musik.erstAufnahmeBeenden"), "error"); return; }
  if (start && laufenderTitel() === start.id) { actions.stop(); return; }
  const woher = herkunft(seite, musik.suche);
  starts++;
  gestartet = woher && { pfad: woher.quellePfad, titel: reihe };
  let liste = reihe.map((x) => eintrag(x, woher));
  if (mischen) liste = liste.map((e) => [Math.random(), e] as const).sort((a, b) => a[0] - b[0]).map(([, e]) => e);
  appState.recordingPlaylist = liste;
  const erster = start ? liste.find((e) => e.path === PRAEFIX + start.id) ?? liste[0] : liste[0];
  void actions.playRecording(erster);
}

/** Bevor ein Titel gelöscht wird (Nutzer 17.12.2026): er verlässt die Spielreihe; läuft er gerade, spielt vorher der
 *  nächste der Reihe an (sonst hält die Wiedergabe an), damit die verschwindende Datei die Kanzel nicht woanders hinwirft */
export function ausReiheNehmen(id: string): void {
  const reihe = (appState.recordingPlaylist as Spieleintrag[] | null) ?? [];
  const pfad = PRAEFIX + id;
  if (!reihe.some((e) => e.path === pfad)) return;
  const stelle = reihe.findIndex((e) => e.path === pfad);
  const ohne = reihe.filter((e) => e.path !== pfad);
  appState.recordingPlaylist = ohne;
  if (gestartet) gestartet = { ...gestartet, titel: gestartet.titel.filter((x) => x.id !== id) };
  if (laufenderTitel() !== id) return;
  const naechster = ohne[stelle] ?? null;
  if (naechster) void actions.playRecording(naechster);
  else actions.stop();
}

let gezaehlt: string | null = null;

/** in App.svelte gestartet: zählt jeden Musiktitel, der zu spielen beginnt */
export function musikZaehlen(): void {
  $effect(() => {
    const id = appState.isPlaying ? laufenderTitel() : null;
    if (!id || id === gezaehlt) return;
    gezaehlt = id;
    void musikquelle.gespielt(id).catch(() => {});
  });
}
