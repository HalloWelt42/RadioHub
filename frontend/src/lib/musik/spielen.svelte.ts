// Musik über die Kanzel (RAD-182): Titel werden Einträge der Spielreihe wie die Titel einer Aufnahme (dieselbe Engine,
// Weiter, Zurück, Spulen), gekennzeichnet mit source "musik". Gezählt wird jeder Titel, der zu spielen beginnt, auch der
// nächste der Reihe; darauf bauen "zuletzt gehört" und "oft gespielt".
import { appState, actions } from "../store.svelte.js";
import { t } from "../i18n.svelte.js";
import type { Spieleintrag } from "../aufnahmen/spielreihe";
import { musikquelle, type Fassung, type Titel } from "./quelle";
import * as engine from "../playerEngine.js";

const PRAEFIX = "musik:";
/** Probehören einer bestimmten Fassung (Aufräumen): zählt nicht als gespielter Titel */
const PRAEFIX_FASSUNG = "musikfassung:";

/** Seiten, auf denen eine Reihe beginnen kann und zu denen der Fokus zurückführt (Nutzer 18.12.2026: kontextabhängig) */
const HERKUNFT = /^\/musik\/(album|listen|kuenstler)\/[^/]+$/;

/** Wo die Reihe gestartet wurde: das Album, die Liste oder der Künstler; sonst (Suche, Übersicht) der Künstler des Titels */
function herkunft(x: Titel): string {
  const hier = location.pathname;
  return HERKUNFT.test(hier) ? hier : `/musik/kuenstler/${x.kuenstler_id}`;
}

export function eintrag(x: Titel, quelle?: string): Spieleintrag {
  return { path: PRAEFIX + x.id, name: x.titel, station_name: x.kuenstler, duration: x.dauer_s, playUrl: musikquelle.ton(x.id), source: "musik",
    quellePfad: quelle ?? herkunft(x), album_id: x.album_id ?? null,
    bild: x.album_id ? musikquelle.albumBild(x.album_id) : null };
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

/** Reihe abspielen, ab `start` (ohne: ab dem ersten); läuft der Titel schon, hält er an */
export function spielen(reihe: Titel[], start?: Titel, mischen = false): void {
  if (!reihe.length) return;
  if (appState.isRecording) { actions.showToast(t("musik.erstAufnahmeBeenden"), "error"); return; }
  if (start && laufenderTitel() === start.id) { actions.stop(); return; }
  const quelle = HERKUNFT.test(location.pathname) ? location.pathname : undefined;
  let liste = reihe.map((x) => eintrag(x, quelle));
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
