// Was dieses Gerät zuletzt hörte (RAD-167), eine Stelle für alle Ansichten: der Sender, ob er beim Verschwinden der Seite
// noch lief (nicht gestoppt, angehalten oder vom Sleep-Timer beendet) und in PRO die Stelle im Puffer des Servers (Sitzung
// und Sekunde). Beim Öffnen steht der Sender bereit; lief er noch, spielt PRO dort weiter, wo man war (playerEngine.fortsetzen).
// Gilt je Gerät und liegt im Browser; ohne Speicher (privates Fenster) gilt nichts.

const SCHLUESSEL = "radiohub_hoerstand";
/** so oft wird die Stelle im Puffer höchstens geschrieben */
export const STELLE_TAKT_MS = 5000;

export interface Sender {
  uuid: string;
  name?: string;
  [feld: string]: unknown;
}

export interface Pufferstelle {
  sitzung: string;
  sekunde: number;
}

export interface Hoerstand {
  sender: Sender;
  spielt: boolean;
  puffer: Pufferstelle | null;
}

export function hoerstand(): Hoerstand | null {
  try {
    const roh = JSON.parse(localStorage.getItem(SCHLUESSEL) ?? "null");
    if (!roh || typeof roh !== "object" || !roh.sender || typeof roh.sender.uuid !== "string") return null;
    const p = roh.puffer;
    const puffer = p && typeof p.sitzung === "string" && Number.isFinite(p.sekunde) ? { sitzung: p.sitzung, sekunde: Number(p.sekunde) } : null;
    return { sender: roh.sender, spielt: roh.spielt === true, puffer };
  } catch {
    return null;
  }
}

function schreiben(s: Hoerstand): void {
  try {
    localStorage.setItem(SCHLUESSEL, JSON.stringify(s));
  } catch {
    /* ohne Speicher gilt nichts */
  }
}

/** ein Sender beginnt zu spielen (die Stelle kommt mit dem Puffer) */
export function senderSpielt(sender: Sender): void {
  if (sender?.uuid) schreiben({ sender, spielt: true, puffer: null });
}

/** Hören endet gewollt (Stopp, Pause, Sleep-Timer, Wechsel zu Folgen oder Aufnahmen): der Sender bleibt, er spielt nur nicht */
export function hoerenEndet(): void {
  const s = hoerstand();
  if (s?.spielt) schreiben({ ...s, spielt: false });
}

let zuletzt = 0;

/** Stelle im Puffer des Servers, höchstens alle STELLE_TAKT_MS; `sofort` beim Verschwinden der Seite */
export function stelleMerken(puffer: Pufferstelle, sofort = false): void {
  const jetzt = Date.now();
  if (!sofort && jetzt - zuletzt < STELLE_TAKT_MS) return;
  const s = hoerstand();
  if (!s?.spielt) return;
  zuletzt = jetzt;
  schreiben({ ...s, puffer });
}
