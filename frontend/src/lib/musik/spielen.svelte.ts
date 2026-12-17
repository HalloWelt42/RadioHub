// Musik über die Kanzel (RAD-182): Titel werden Einträge der Spielreihe wie die Titel einer Aufnahme (dieselbe Engine,
// Weiter, Zurück, Spulen), gekennzeichnet mit source "musik". Gezählt wird jeder Titel, der zu spielen beginnt, auch der
// nächste der Reihe; darauf bauen "zuletzt gehört" und "oft gespielt".
import { appState, actions } from "../store.svelte.js";
import { t } from "../i18n.svelte.js";
import type { Spieleintrag } from "../aufnahmen/spielreihe";
import { musikquelle, type Titel } from "./quelle";
import * as engine from "../playerEngine.js";

const PRAEFIX = "musik:";

export function eintrag(x: Titel): Spieleintrag {
  return { path: PRAEFIX + x.id, name: x.titel, station_name: x.kuenstler, duration: x.dauer_s, playUrl: musikquelle.ton(x.id), source: "musik",
    quellePfad: `/musik/kuenstler/${x.kuenstler_id}`, album_id: x.album_id ?? null,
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
  return appState.playerMode === "recording" && (appState.isPlaying || appState.isPaused) && r?.source === "musik" ? r.path.slice(PRAEFIX.length) : null;
}

/** Reihe abspielen, ab `start` (ohne: ab dem ersten); läuft der Titel schon, hält er an */
export function spielen(reihe: Titel[], start?: Titel, mischen = false): void {
  if (!reihe.length) return;
  if (appState.isRecording) { actions.showToast(t("musik.erstAufnahmeBeenden"), "error"); return; }
  if (start && laufenderTitel() === start.id) { actions.stop(); return; }
  let liste = reihe.map(eintrag);
  if (mischen) liste = liste.map((e) => [Math.random(), e] as const).sort((a, b) => a[0] - b[0]).map(([, e]) => e);
  appState.recordingPlaylist = liste;
  const erster = start ? liste.find((e) => e.path === PRAEFIX + start.id) ?? liste[0] : liste[0];
  void actions.playRecording(erster);
}

/** Titel gleich nach dem laufenden einreihen; ohne laufende Musik spielt er sofort */
export function alsNaechstes(x: Titel): void {
  const reihe = (appState.recordingPlaylist as Spieleintrag[] | null) ?? [];
  const jetzt = laufenderTitel();
  if (!jetzt) { spielen([x]); return; }
  const ohne = reihe.filter((e) => e.path !== PRAEFIX + x.id);
  const stelle = ohne.findIndex((e) => e.path === PRAEFIX + jetzt);
  ohne.splice(stelle + 1, 0, eintrag(x));
  appState.recordingPlaylist = ohne;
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
