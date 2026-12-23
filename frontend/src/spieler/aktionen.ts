// Aktionen der Kanzel: dieselben Wege in Engine und Store wie früher in HiFiPlayer (Wiedergabe, Pause, Stopp, Aufnahme,
// Senderwechsel, Spulen, Live, Original oder Zeitversatz, Reihenfolge, Bitrate des Zeitversatzes, Sprung zur Quelle).
// Die Bausteine rufen nur diese Funktionen; die Technik der Wiedergabe bleibt in lib/playerEngine.js.
import { LAUFENDE_ZEILE } from "../lib/musik/herkunft";
import { actions } from "../lib/store.svelte.js";
import { app } from "./app";
import * as engine from "../lib/playerEngine.js";
import { naechsteReihenfolge } from "./kanzel";
import { tonelement } from "./tonelement";
import { puffer } from "./puffer.svelte";
import { blaetternInAufnahme, springtTitel, ZURUECK_SCHWELLE_S } from "./kanzel";
import { nachbarstelle } from "../lib/reihenfolge.js";
import { ARTEN } from "../lib/podcasts/arten";
import { bitratenwahlLesen, bitratenwahlSetzen } from "../lib/bitratenwahl.js";
import type { Bitratenwahl } from "./kanzel";

/** Die Taste Spielen (und die Leertaste), streng nach einer Regel (Nutzer 20.11.2026): sie bleibt Spielen und beendet
 *  nie; beendet wird nur über Stopp. Gestoppt startet sie die Quelle, beim Spielen hält sie an, in der Pause geht es
 *  weiter (Zeitversatz, Folge und Aufnahme an derselben Stelle, ein direkter Strom neu ab live, playerEngine.resume).
 *  Während einer Aufnahme tut sie nichts. */
export function spielenOderPause(): void {
  if (app.isRecording) return;
  if (app.isPaused) engine.resume();
  else if (app.isPlaying) engine.pause();
  else quelleStarten();
}

/** Die geladene Quelle an der Stelle `sekunde` hören: springen und, war sie angehalten, weiterspielen. Liefert false,
 *  wenn gerade nichts geladen ist (dann muss die Quelle erst gestartet werden). */
export function hoerenAb(sekunde: number): boolean {
  if (app.isRecording || !(app.isPlaying || app.isPaused)) return false;
  const ton = tonelement();
  ton.currentTime = sekunde;
  if (app.isPaused) engine.resume();
  // angehalten, ohne dass die Kanzel es weiß (etwa über die Medientasten des Rechners): das Tonelement selbst spielen
  else if (ton.paused) void ton.play().catch(() => {});
  return true;
}

/** Die gewählte Quelle von vorn laden (auch: neu verbinden nach einem Fehler) */
export function quelleStarten(): void {
  if (app.currentStation) engine.playStation(app.currentStation);
  else if (app.currentEpisode) engine.playPodcast(app.currentEpisode, app.currentEpisode?.podcast);
  else if (app.currentRecording) engine.playRecording(app.currentRecording);
}

/** Stopp beendet das Hören und eine laufende Aufnahme (RAD-83, Nutzer 22.11.2026) */
export async function stoppen(): Promise<void> {
  if (app.isRecording) await actions.stopRecording();
  engine.stop();
}

/** Taste Aufnahme: starten, läuft sie schon, beenden */
export function aufnehmen(): void {
  if (app.isRecording) actions.stopRecording();
  else actions.startRecording();
}

/** Zurück (RAD-60): hinter live im Zeitversatz an den Anfang des Titels, kurz nach dem Anfang zum vorherigen;
 *  ebenso in den Titeln einer Aufnahme (RAD-140), sonst der vorherige Sender (Folge) */
export function zurueck(): void {
  if (app.isRecording) {
    if (blaetternInAufnahme(app, -1)) puffer.vorher();
    return;
  }
  if (springtTitel(app)) puffer.vorher();
  else if (app.playerMode === "recording" && (tonelement().currentTime > ZURUECK_SCHWELLE_S || !hatVorigen())) tonelement().currentTime = 0;
  else actions.navigatePrev();
}

/** Vor (RAD-60): hinter live im Zeitversatz zum nächsten Titel, nach dem letzten an live; sonst der nächste Sender */
export function vor(): void {
  if (app.isRecording) {
    if (blaetternInAufnahme(app, 1) && !puffer.weiter()) live();
    return;
  }
  if (!springtTitel(app)) actions.navigateNext();
  else if (!puffer.weiter()) live();
}

const hatVorigen = (): boolean => nachbarstelle(app.recordingPlaylist.length,
  app.recordingPlaylist.findIndex((x) => x.path === app.currentRecording?.path), -1, app.playMode) !== null;

/** lang gedrückt: immer der Sender (Folge, Titel), auch im Zeitversatz; während einer Aufnahme wie kurz (RAD-83) */
export function zurueckSender(): void {
  if (app.isRecording) zurueck();
  else actions.navigatePrev();
}

export function vorSender(): void {
  if (app.isRecording) vor();
  else actions.navigateNext();
}

export function spulen(sekunden: number): void {
  engine.skip(sekunden);
}

export function live(): void {
  engine.goLive();
}

export function lautstaerke(wert: number): void {
  engine.setVolume(wert);
}

export function reihenfolgeWeiter(): void {
  app.playMode = naechsteReihenfolge(app.playMode);
}

/** Original oder Zeitversatz; die Kanzel hält die Taste gedrückt, bis der neue Modus gilt */
export function modusWechseln(): string {
  const vorher = app.playerMode;
  engine.toggleStreamMode();
  return vorher;
}

// ─── Bitrate des Zeitversatzes: Vorgabe des Nutzers, dauerhaft im Browser ───
/** gemerkte Wahl der Bitrate des Zeitversatzes (RAD-92, lib/bitratenwahl.js) */
export function bitrateLesen(): Bitratenwahl {
  return bitratenwahlLesen();
}

/** Neue Bitrate merken; läuft der Zeitversatz, startet er mit ihr neu (höchstens 15 Sekunden, bis er wieder steht) */
export async function bitrateSetzen(wert: Bitratenwahl): Promise<void> {
  bitratenwahlSetzen(wert);
  if (app.playerMode !== "hls" || !app.currentStation) return;
  await engine.restartHLS();
  for (let i = 0; i < 30 && !app.hlsActive; i++) await new Promise((r) => setTimeout(r, 500));
}

// ─── Sprung zur Quelle: Sender, Podcast oder Aufnahme in ihrem Bereich ───
export function zurQuelle(varianten = false): void {
  const modus = app.playerMode;
  const ts = Date.now();
  if (app.currentEpisode && (modus === "podcast" || modus === "hls")) {
    const podcast = app.podcastPlaylistPodcast;
    app.sourceJumpRequest = { type: "podcast", id: podcast?.id, ts };
    const basis = ARTEN[podcast?.art === "hoerspiel" ? "hoerspiel" : "podcast"].pfad;    // Hörspiele unter ihrem Menüpunkt (RAD-181)
    actions.navigateTo(podcast?.id ? `${basis}/${podcast.id}` : basis);
  } else if (modus === "hls" || modus === "direct") {
    const uuid = app.currentStation?.uuid;
    app.sourceJumpRequest = { type: "radio", id: uuid, ts, varianten };
    actions.navigateTo(uuid ? `/radio/${uuid}` : "/radio");
  } else if (modus === "recording") {
    const aufnahme = app.currentRecording;
    if (aufnahme?.quellePfad) {
      // Musik (und andere Quellen mit eigener Seite): dorthin, wo gestartet wurde; die Seite rollt zur laufenden Zeile
      app.sourceJumpRequest = { type: "musik", id: aufnahme.path, ts };
      actions.navigateTo(aufnahme.quellePfad);
      return;
    }
    app.sourceJumpRequest = { type: "recording", id: aufnahme?.session_id, ts };
    actions.navigateTo(aufnahme?.session_id ? `/aufnahmen/${aufnahme.session_id}` : "/aufnahmen");
  }
}

/** Fokus: zum Laufenden. Steht der laufende Musiktitel schon auf der offenen Seite, bleibt sie und rollt nur hin (RAD-205) */
export function zumLaufenden(): void {
  const musiktitel = app.playerMode === "recording" && app.currentRecording?.quellePfad;
  if (musiktitel && document.querySelector(LAUFENDE_ZEILE))
    app.sourceJumpRequest = { type: "musik", id: app.currentRecording?.path, ts: Date.now() };
  else zurQuelle();
}

/** Andere Variante des Senders wählen (nach einem Fehler: Codec, Verbindung): zum Sender, seine Varianten aufgeklappt */
export function andereVariante(): void {
  zurQuelle(true);
}
