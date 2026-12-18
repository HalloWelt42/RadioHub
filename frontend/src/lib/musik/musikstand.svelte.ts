// Was dieses Gerät zuletzt an Musik hörte (RAD-182, Nutzer 18.12.2026: nach dem Neuladen fortsetzen), das Gegenstück zum
// Hörstand der Sender (RAD-167): die Spielreihe, der laufende Titel darin, die Stelle in Sekunden und ob er beim
// Verschwinden der Seite noch lief. Beim Öffnen spielt die Kanzel dort weiter, wo man war; angehalten oder gestoppt
// bleibt es still, wie beim Radio. Gilt je Gerät und liegt im Browser; ohne Speicher (privates Fenster) gilt nichts.
import { appState } from "../store.svelte.js";
import type { Spieleintrag } from "../aufnahmen/spielreihe";
import { laufenderTitel, reiheUebernehmen } from "./spielen.svelte";

const SCHLUESSEL = "radiohub_musikstand";
/** so oft wird die Stelle höchstens geschrieben */
const TAKT_MS = 5000;

interface Musikstand {
  reihe: Record<string, unknown>[];
  aktuell: number;
  stelle: number;
  spielt: boolean;
}

function lesen(): Musikstand | null {
  try {
    const roh = JSON.parse(localStorage.getItem(SCHLUESSEL) ?? "null");
    if (!roh || !Array.isArray(roh.reihe) || !roh.reihe.length || !Number.isFinite(roh.aktuell)) return null;
    return { reihe: roh.reihe, aktuell: Number(roh.aktuell), stelle: Number(roh.stelle) || 0, spielt: roh.spielt === true };
  } catch {
    return null;
  }
}

function schreiben(s: Musikstand): void {
  try {
    localStorage.setItem(SCHLUESSEL, JSON.stringify(s));
  } catch {
    /* ohne Speicher gilt nichts */
  }
}

/** Reihe ohne die je Gerät entstehenden Adressen (Ton, Bild); reiheUebernehmen setzt sie beim Öffnen neu */
function reiheJetzt(): { reihe: Record<string, unknown>[]; aktuell: number } | null {
  const reihe = (appState.recordingPlaylist as Spieleintrag[] | null) ?? [];
  const laufend = appState.currentRecording as Spieleintrag | null;
  const aktuell = laufend ? reihe.findIndex((e) => e.path === laufend.path) : -1;
  if (aktuell < 0) return null;
  return { reihe: reihe.map(({ playUrl: _ton, bild: _bild, ...rest }) => rest), aktuell };
}

let ton: HTMLAudioElement | null = null;

function stelleJetzt(): number {
  return Math.floor(ton?.currentTime || 0);
}

let zuletzt = 0;
let warMusik = false;
let letzterTitel: string | null = null;

/** Stelle beim Schreiben: derselbe Titel die laufende Zeit; ein neuer Titel 0, denn das Tonelement trägt in diesem
 *  Augenblick noch die Zeit des alten; nach dem Öffnen (noch kein Titel gesehen) die gemerkte Stelle des Titels */
function stelleFuer(id: string): number {
  if (id === letzterTitel) return stelleJetzt();
  const gemerkt = lesen();
  const wiederaufnahme = letzterTitel === null && (gemerkt?.reihe[gemerkt.aktuell] as { path?: string } | undefined)?.path === `musik:${id}`;
  return wiederaufnahme ? gemerkt!.stelle : 0;
}

/** in App.svelte gestartet: hält den Musikstand aktuell, solange Musik in der Kanzel steht */
export function musikstandFuehren(element: HTMLAudioElement): void {
  ton = element;
  $effect(() => {
    const id = laufenderTitel();
    const spielt = appState.isPlaying && !appState.isPaused;
    if (id) {
      const r = reiheJetzt();
      const stelle = stelleFuer(id);
      if (r) schreiben({ ...r, stelle, spielt });
      letzterTitel = id;
      warMusik = true;
    } else if (warMusik) {
      // Musik endet gewollt (Stopp, anderer Sender, Folge): nach dem Öffnen nicht von selbst weiter
      const s = lesen();
      if (s) schreiben({ ...s, spielt: false });
      warMusik = false;
    }
  });

  const stelleSichern = (sofort: boolean) => {
    if (!laufenderTitel() || !appState.isPlaying || appState.isPaused) return;
    const jetzt = Date.now();
    if (!sofort && jetzt - zuletzt < TAKT_MS) return;
    zuletzt = jetzt;
    const s = lesen();
    if (s) schreiben({ ...s, stelle: stelleJetzt() });
  };
  element.addEventListener("timeupdate", () => stelleSichern(false));
  addEventListener("pagehide", () => stelleSichern(true));
}

/** Einmal beim Öffnen: lief Musik, spielt sie an derselben Stelle weiter; liefert, ob sie übernommen hat */
export function musikFortsetzen(): boolean {
  const s = lesen();
  if (!s?.spielt) return false;
  reiheUebernehmen(s.reihe, s.aktuell, s.stelle);
  return true;
}
