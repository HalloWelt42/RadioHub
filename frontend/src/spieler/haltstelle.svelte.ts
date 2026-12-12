// Halt am Ende eines geteilten Bereichs (RAD-173): wer einen Link mit Von und Bis öffnet, hört genau diesen Bereich,
// danach hält die Wiedergabe an. Der Halt gilt einmal und nur für die Folge, für die er gesetzt wurde: Wechselt die
// Folge, springt man selbst über das Bis hinaus oder hat er angehalten, ist er weg, und man hört normal weiter.
// Hängt wie der Werbesprung am einen Tonelement der Seite, gleich ob Rechner oder Telefon.
import { untrack } from "svelte";
import { appState } from "../lib/store.svelte.js";
import { anhaengen, tonelement } from "./tonelement";

type Halt = { folgeId: number; bis: number };

class Haltstelle {
  halt = $state<Halt | null>(null);

  /** beim Abspielen eines geteilten Bereichs: an dieser Stelle der Folge anhalten */
  setzen(folgeId: number, bis: number): void {
    this.halt = { folgeId, bis };
  }

  aufheben(): void {
    this.halt = null;
  }

  /** die laufende Folge wechselt: ein Halt für eine andere Folge verfällt */
  folgen(folgeId: number | null): void {
    if (this.halt && this.halt.folgeId !== folgeId) this.halt = null;
  }

  /** während der Wiedergabe: Bis erreicht, also anhalten und den Halt verbrauchen */
  pruefen(ton: HTMLAudioElement, pausieren: () => void): void {
    if (!this.halt || ton.paused || ton.seeking || ton.currentTime < this.halt.bis) return;
    this.halt = null;
    pausieren();
  }

  /** nach einem Sprung: wer selbst hinter das Bis springt, will weiterhören */
  gesprungen(ton: HTMLAudioElement): void {
    if (this.halt && ton.currentTime > this.halt.bis) this.halt = null;
  }
}

export const haltstelle = new Haltstelle();

let gestartet = false;

/** einmal je Seite: der laufenden Folge folgen und am Tonelement prüfen */
export function haltstelleStarten(pausieren: () => void): void {
  if (gestartet) return;
  gestartet = true;
  $effect.root(() => {
    $effect(() => {
      const id = (appState.currentEpisode as { id?: number } | null)?.id ?? null;
      untrack(() => haltstelle.folgen(id));
    });
  });
  const ton = tonelement();
  anhaengen({ timeupdate: () => haltstelle.pruefen(ton, pausieren), seeked: () => haltstelle.gesprungen(ton) });
}
