// Was gerade läuft (RAD-159): Folge und Sender bleiben nach Stopp, am Ende und in der Pause stehen, zählen dann aber nicht
// als laufend; die Listen zeigen wieder die Abspieltaste.
import { describe, expect, it, vi } from "vitest";

const z = vi.hoisted(() => ({ isPlaying: false, isPaused: false, currentEpisode: null as { id: number } | null, currentStation: null as { uuid: string } | null }));
vi.mock("../src/lib/store.svelte.js", () => ({ appState: z }));
import { laufendeFolge, laufenderSender } from "../src/spieler/app";

describe("laufende Folge und laufender Sender", () => {
  it("spielt: die Folge und der Sender zählen", () => {
    Object.assign(z, { isPlaying: true, isPaused: false, currentEpisode: { id: 7 }, currentStation: { uuid: "s1" } });
    expect(laufendeFolge()).toBe(7);
    expect(laufenderSender()).toBe("s1");
  });

  it("angehalten: nichts läuft", () => {
    Object.assign(z, { isPlaying: true, isPaused: true, currentEpisode: { id: 7 }, currentStation: null });
    expect(laufendeFolge()).toBeNull();
  });

  it("gestoppt oder zu Ende: die Folge bleibt stehen, läuft aber nicht", () => {
    Object.assign(z, { isPlaying: false, isPaused: false, currentEpisode: { id: 7 }, currentStation: { uuid: "s1" } });
    expect(laufendeFolge()).toBeNull();
    expect(laufenderSender()).toBeNull();
  });
});
