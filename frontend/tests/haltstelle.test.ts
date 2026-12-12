// Halt am Ende eines geteilten Bereichs (RAD-173): bei Bis hält die Wiedergabe einmal an; ein Sprung hinter Bis, eine
// andere Folge oder das Aufheben nehmen den Halt weg.
import { describe, expect, it, vi } from "vitest";

vi.mock("../src/lib/store.svelte.js", () => ({ appState: { currentEpisode: null } }));
vi.mock("../src/spieler/tonelement", () => ({ anhaengen: () => () => {}, tonelement: () => ({}) }));

const { haltstelle } = await import("../src/spieler/haltstelle.svelte");

const ton = (currentTime: number, paused = false, seeking = false) => ({ currentTime, paused, seeking }) as HTMLAudioElement;

describe("Haltstelle", () => {
  it("hält bei Bis genau einmal an", () => {
    const pausieren = vi.fn();
    haltstelle.setzen(7, 66);
    haltstelle.pruefen(ton(65.8), pausieren);
    expect(pausieren).not.toHaveBeenCalled();
    haltstelle.pruefen(ton(66.1), pausieren);
    expect(pausieren).toHaveBeenCalledTimes(1);
    haltstelle.pruefen(ton(66.4), pausieren);
    expect(pausieren).toHaveBeenCalledTimes(1);
  });

  it("prüft nicht, solange angehalten ist oder gesprungen wird", () => {
    const pausieren = vi.fn();
    haltstelle.setzen(7, 66);
    haltstelle.pruefen(ton(70, true), pausieren);
    haltstelle.pruefen(ton(70, false, true), pausieren);
    expect(pausieren).not.toHaveBeenCalled();
    expect(haltstelle.halt).not.toBeNull();
  });

  it("ein Sprung hinter Bis hebt den Halt auf, einer davor nicht", () => {
    haltstelle.setzen(7, 66);
    haltstelle.gesprungen(ton(30));
    expect(haltstelle.halt).not.toBeNull();
    haltstelle.gesprungen(ton(120));
    expect(haltstelle.halt).toBeNull();
  });

  it("eine andere Folge hebt den Halt auf, dieselbe nicht", () => {
    haltstelle.setzen(7, 66);
    haltstelle.folgen(7);
    expect(haltstelle.halt).not.toBeNull();
    haltstelle.folgen(8);
    expect(haltstelle.halt).toBeNull();
  });
});
