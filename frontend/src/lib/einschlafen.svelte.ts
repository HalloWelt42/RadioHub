// Einschlaf-Timer (RAD-157): nach der gewählten Zeit endet das Hören wie mit Stopp; eine laufende Aufnahme läuft weiter.
// Ein Tipp auf die Taste mit der Stoppuhr startet mit der vorgewählten Zeit, ein weiterer öffnet die Wahl (verlängern, andere Zeit, Ende
// der Folge, aus). In der letzten Zeit wird der Ton langsam leiser, wo das Gerät die Lautstärke stellen lässt (am iPhone
// nicht: dort stoppt er ohne Leiserwerden, und die Einstellung dazu fehlt, RAD-161). "Von
// selbst" startet den Timer, wenn das Hören im eingestellten Zeitraum beginnt. Alles gilt für dieses Gerät und liegt im
// Browser (Basis und Pro gleich); die Einstellungen zeigen lib/einstellungen/geraet und die Telefoneinstellungen.
import * as engine from "./playerEngine.js";
import { appState } from "./store.svelte.js";
import { imZeitraum, zeitraumZeiten } from "./telefon/zeitplan.js";
import { wunsch } from "./telefon/verbindung.svelte.js";

export const EINSCHLAF_MINUTEN = [15, 30, 45, 60, 90] as const;
/** Dauer des Leiserwerdens in Sekunden; 0: ohne */
export const LEISER_SEKUNDEN = [0, 30, 60, 120, 300] as const;
/** um so viel verlängert ein Tipp in der Wahl */
export const VERLAENGERN_MIN = 15;
/** Grenzen des Zeitraums für "von selbst" (wie die Zeitansage in halben Stunden) */
export const ZEITRAUM_SCHRITT_MIN = 30;

const SCHLUESSEL = "radiohub_einschlafen";
const TAKT_MS = 500;

export interface Einschlafplan {
  minuten: number;
  leiser: number;
  vonSelbst: boolean;
  von: string;
  bis: string;
}

const VORGABE: Einschlafplan = { minuten: 30, leiser: 60, vonSelbst: false, von: "22:00", bis: "05:00" };
const UHRZEIT = /^([01]\d|2[0-3]):[0-5]\d$/;

/** gespeicherten Plan prüfen: Unbekanntes fällt auf die Vorgabe */
export function planPruefen(roh: unknown): Einschlafplan {
  const p = (roh && typeof roh === "object" ? roh : {}) as Partial<Einschlafplan>;
  return {
    minuten: (EINSCHLAF_MINUTEN as readonly number[]).includes(Number(p.minuten)) ? Number(p.minuten) : VORGABE.minuten,
    leiser: (LEISER_SEKUNDEN as readonly number[]).includes(Number(p.leiser)) ? Number(p.leiser) : VORGABE.leiser,
    vonSelbst: typeof p.vonSelbst === "boolean" ? p.vonSelbst : VORGABE.vonSelbst,
    von: typeof p.von === "string" && UHRZEIT.test(p.von) ? p.von : VORGABE.von,
    bis: typeof p.bis === "string" && UHRZEIT.test(p.bis) ? p.bis : VORGABE.bis,
  };
}

function lesen(): Einschlafplan {
  try {
    return planPruefen(JSON.parse(localStorage.getItem(SCHLUESSEL) ?? "null"));
  } catch {
    return planPruefen(null);
  }
}

export const plan = $state<Einschlafplan>(lesen());

/** Plan ändern; gespeichert wird der geprüfte ganze Plan */
export function planSetzen(teil: Partial<Einschlafplan>): void {
  Object.assign(plan, planPruefen({ ...plan, ...teil }));
  try {
    localStorage.setItem(SCHLUESSEL, JSON.stringify(plan));
  } catch {
    /* privates Fenster: gilt bis zum Neuladen */
  }
}

export const zeitraumWahl = (): string[] => zeitraumZeiten(ZEITRAUM_SCHRITT_MIN);

/** Lauf des Timers: Ende als Uhrzeit (ms) oder bis zum Ende der Folge; rest in Sekunden, im Takt nachgeführt */
export const lauf = $state({ ende: null as number | null, folgenende: false, rest: 0, wahlOffen: false });

export const laeuft = (): boolean => lauf.ende !== null || lauf.folgenende;

/** Rest als Uhr (mm:ss, ab einer Stunde h:mm:ss) */
export function restUhr(sekunden = lauf.rest): string {
  const s = Math.max(0, Math.ceil(sekunden));
  const h = Math.floor(s / 3600), m = Math.floor((s % 3600) / 60), x = String(s % 60).padStart(2, "0");
  return h ? `${h}:${String(m).padStart(2, "0")}:${x}` : `${m}:${x}`;
}

/** Spielt gerade eine Datei (Folge oder Aufnahme), deren Ende man wählen kann? */
export const mitFolgenende = (): boolean => engine.restDerDatei() !== null;

let uhr: ReturnType<typeof setInterval> | null = null;

function takt(): void {
  const rest = lauf.folgenende ? engine.restDerDatei() : lauf.ende !== null ? (lauf.ende - Date.now()) / 1000 : null;
  if (rest === null) {
    if (lauf.folgenende) aus();   // die Datei spielt nicht mehr
    return;
  }
  lauf.rest = rest;
  if (engine.ausblendbar()) engine.ausblenden(plan.leiser > 0 && rest < plan.leiser ? Math.max(0, rest / plan.leiser) : 1);
  if (!lauf.folgenende && rest <= 0) ablaufen();
}

function ticken(): void {
  if (uhr === null) uhr = setInterval(takt, TAKT_MS);
  takt();
}

/** abgelaufen: Hören endet wie mit Stopp (eine Aufnahme läuft weiter), danach wieder volle Lautstärke */
function ablaufen(): void {
  beenden();
  wunsch.spielen = false;   // ein gewollter Halt wie Stopp: der Wächter der Weckeransicht verbindet nicht neu (RAD-160)
  void engine.stop().finally(() => engine.ausblenden(1));
}

function beenden(): void {
  if (uhr !== null) clearInterval(uhr);
  uhr = null;
  lauf.ende = null;
  lauf.folgenende = false;
  lauf.rest = 0;
  lauf.wahlOffen = false;
}

/** Timer mit dieser Zeit (Minuten ab jetzt) starten oder neu setzen */
export function starten(minuten = plan.minuten): void {
  lauf.folgenende = false;
  lauf.ende = Date.now() + minuten * 60_000;
  lauf.wahlOffen = false;
  ticken();
}

/** bis zum Ende der laufenden Folge oder Aufnahme */
export function bisFolgenende(): void {
  if (!mitFolgenende()) return;
  lauf.ende = null;
  lauf.folgenende = true;
  lauf.wahlOffen = false;
  ticken();
}

/** um VERLAENGERN_MIN verlängern (bis zum Folgenende: ab jetzt gerechnet) */
export function verlaengern(): void {
  starten(Math.ceil(Math.max(0, lauf.rest) / 60) + VERLAENGERN_MIN);
}

/** Timer aus, der Ton wieder in voller Lautstärke */
export function aus(): void {
  beenden();
  engine.ausblenden(1);
}

/** Taste mit der Stoppuhr: aus, dann starten mit der vorgewählten Zeit; läuft er, die Wahl öffnen oder schließen */
export function timerTippen(): void {
  if (laeuft()) lauf.wahlOffen = !lauf.wahlOffen;
  else starten();
}

/** Hören hat begonnen oder geendet: endet es, endet der Timer; beginnt es im Zeitraum, startet er von selbst */
export function hoerenGeaendert(spielt: boolean, jetzt = new Date()): void {
  if (!spielt) {
    if (laeuft()) aus();
  } else if (!laeuft() && plan.vonSelbst && imZeitraum(plan, jetzt)) {
    starten();
  }
}

/** einmal beim Start der App: die Wiedergabe fragt am Ende einer Datei, der Wechsel des Hörens geht an hoerenGeaendert */
export function einschlafenBinden(): () => void {
  engine.haltNachEndeSetzen(() => lauf.folgenende);
  let spielte = !!appState.isPlaying;
  return $effect.root(() => {
    $effect(() => {
      const spielt = !!appState.isPlaying;
      if (spielt === spielte) return;
      spielte = spielt;
      hoerenGeaendert(spielt);
    });
  });
}
