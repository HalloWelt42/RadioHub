// Das eine Tonelement der Seite (RAD-28): Rechner und Telefon wechseln beim Ändern der Fenstergröße die ganze Ansicht;
// hätte jede ihr eigenes Element, risse der Ton bei jedem Wechsel ab. Es lebt deshalb außerhalb der Ansichten, ist
// einmal an die Engine gebunden, und die Ansichten hängen nur ihre Ereignisse an (und beim Abbau wieder ab).
import * as engine from "../lib/playerEngine.js";
import { hoerstand } from "../lib/hoerstand";
import { appState } from "../lib/store.svelte.js";
import { stummVerbinden } from "../lib/stumm";
import { app, type AppZustand } from "./app";

let element: HTMLAudioElement | null = null;

export function tonelement(): HTMLAudioElement {
  if (element) return element;
  // ohne crossorigin: Ströme kommen in Basic direkt vom Sender, und die meisten Sender schicken keine CORS-Kopfzeilen;
  // mit dem Merkmal verweigerte der Browser sie ganz (RAD-10)
  const neu = document.createElement("audio");
  neu.preload = "none";
  neu.hidden = true;
  neu.addEventListener("ended", () => engine.handleEnded());
  neu.addEventListener("error", (e) => engine.handleError(e));
  document.body.append(neu);
  engine.init(neu, appState);
  stummVerbinden(neu);
  element = neu;
  // beim Verschwinden der Seite die Stelle im Puffer sichern, beim Öffnen weiterhören (RAD-167)
  addEventListener("pagehide", () => engine.hoerstandSichern(true));
  queueMicrotask(wiederherstellen);
  return neu;
}

/** Wer beim Öffnen vor dem Sender fortsetzen darf (Musik, RAD-182); liefert true, wenn er übernommen hat. Die Bereiche
 *  melden sich selbst an, die Kanzel kennt sie nicht. */
const vorrangBeimOeffnen: (() => boolean)[] = [];
export function beimOeffnenFortsetzen(f: () => boolean): void {
  vorrangBeimOeffnen.push(f);
}

/** Einmal beim Öffnen: der zuletzt gehörte Sender steht bereit; lief er noch, spielt PRO dort weiter, wo man war (RAD-167) */
function wiederherstellen(): void {
  const s = hoerstand();
  if (appState.isPlaying || appState.currentStation || appState.currentEpisode || appState.currentRecording) return;
  if (vorrangBeimOeffnen.some((f) => f())) return;
  if (!s) return;
  app.currentStation = s.sender as AppZustand["currentStation"];
  if (s.spielt && engine.faehigkeiten().zeitversatz) void engine.fortsetzen(s.sender, s.puffer);
}

type Ereignisse = Partial<Record<keyof HTMLMediaElementEventMap, (e: Event) => void>>;

/** Ereignisse für die Lebensdauer einer Ansicht anhängen; liefert das Abhängen (für die Rückgabe eines $effect). */
export function anhaengen(ereignisse: Ereignisse): () => void {
  const ton = tonelement();
  const paare = Object.entries(ereignisse) as [string, (e: Event) => void][];
  for (const [name, f] of paare) ton.addEventListener(name, f);
  return () => { for (const [name, f] of paare) ton.removeEventListener(name, f); };
}
