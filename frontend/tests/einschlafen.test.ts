// Sleep-Timer (RAD-157): ein Tipp startet mit der vorgewählten Zeit, ein weiterer öffnet die Wahl; am Ende leiser, dann
// wie Stopp; bis zum Ende der Folge hält die Wiedergabe statt weiterzuspielen; endet das Hören, endet der Timer; "von
// selbst" startet ihn nur im Zeitraum; der Plan bleibt im Gerät und Unbekanntes fällt auf die Vorgabe.
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

const h = vi.hoisted(() => {
  // der Plan liegt im Speicher des Browsers; hier ein einfacher Ersatz (Umgebung node)
  const speicher = new Map<string, string>();
  (globalThis as { localStorage?: unknown }).localStorage = { getItem: (k: string) => speicher.get(k) ?? null,
    setItem: (k: string, v: string) => { speicher.set(k, String(v)); }, removeItem: (k: string) => { speicher.delete(k); }, clear: () => speicher.clear() };
  return {
  zustand: { isPlaying: false, playerMode: "none" } as { isPlaying: boolean; playerMode: string },
  blende: [] as number[], ausblendbar: true, stopps: 0, rest: null as number | null, halt: null as null | (() => boolean),
  };
});
vi.mock("../src/lib/store.svelte.js", async () => {
  const { zustand } = await import("./hilfen/einschlaf-zustand.svelte");
  h.zustand = zustand;
  return { appState: zustand };
});
vi.mock("../src/lib/playerEngine.js", () => ({
  ausblenden: (a: number) => { h.blende.push(a); },
  ausblendbar: () => h.ausblendbar,
  stop: () => { h.stopps++; h.zustand.isPlaying = false; return Promise.resolve(); },
  restDerDatei: () => h.rest,
  haltNachEndeSetzen: (f: () => boolean) => { h.halt = f; },
  beiEnde: () => () => {},
}));

import { wunsch } from "../src/lib/telefon/verbindung.svelte.js";
import { aus, bisFolgenende, einschlafenBinden, hoerenGeaendert, lauf, laeuft, timerTippen, plan, planPruefen, planSetzen, restUhr, starten, verlaengern } from "../src/lib/einschlafen.svelte";

let loesen: () => void = () => {};
beforeEach(() => {
  vi.useFakeTimers();
  vi.setSystemTime(new Date(2026, 10, 29, 23, 0, 0));
  localStorage.clear();
  planSetzen({ minuten: 30, leiser: 60, vonSelbst: false, von: "22:00", bis: "05:00" });
  aus();
  h.blende.length = 0; h.stopps = 0; h.rest = null; h.ausblendbar = true;
  h.zustand.isPlaying = false; h.zustand.playerMode = "radio";
  loesen = einschlafenBinden();
});
afterEach(() => { loesen(); aus(); vi.useRealTimers(); });

describe("Sleep-Timer", () => {
  it("ein Tipp startet mit der vorgewählten Zeit, der zweite öffnet die Wahl", () => {
    timerTippen();
    expect(laeuft()).toBe(true);
    expect(lauf.rest).toBe(30 * 60);
    expect(restUhr()).toBe("30:00");
    expect(lauf.wahlOffen).toBe(false);
    timerTippen();
    expect(lauf.wahlOffen).toBe(true);
    starten(15);
    expect(lauf.wahlOffen).toBe(false);
    expect(lauf.rest).toBe(15 * 60);
  });

  it("am Ende leiser, dann wie Stopp, danach wieder volle Lautstärke", async () => {
    starten(15);
    vi.advanceTimersByTime(15 * 60_000 - 30_000);
    expect(h.blende.at(-1)).toBeCloseTo(0.5, 1);
    expect(h.stopps).toBe(0);
    vi.advanceTimersByTime(31_000);
    expect(h.stopps).toBe(1);
    expect(laeuft()).toBe(false);
    await Promise.resolve();
    expect(h.blende.at(-1)).toBe(1);
  });

  it("abgelaufen ist ein gewollter Halt: der Wächter der Weckeransicht verbindet nicht neu (RAD-160)", () => {
    wunsch.spielen = true;
    starten(15);
    vi.advanceTimersByTime(15 * 60_000 + 1000);
    expect(h.stopps).toBe(1);
    expect(wunsch.spielen).toBe(false);
  });

  it("am iPhone (Lautstärke nicht stellbar): kein Ausblenden, der Timer stoppt trotzdem (RAD-161)", () => {
    h.ausblendbar = false;
    starten(15);
    vi.advanceTimersByTime(15 * 60_000 + 1000);
    expect(h.blende.filter((b) => b < 1)).toEqual([]);
    expect(h.stopps).toBe(1);
  });

  it("ohne Leiserwerden bleibt die Lautstärke bis zum Ende voll", () => {
    planSetzen({ leiser: 0 });
    starten(15);
    vi.advanceTimersByTime(15 * 60_000 - 1000);
    expect(h.blende.every((b) => b === 1)).toBe(true);
  });

  it("verlängern rechnet ab dem Rest", () => {
    starten(15);
    vi.advanceTimersByTime(5 * 60_000);
    verlaengern();
    expect(Math.round(lauf.rest / 60)).toBe(25);
  });

  it("bis zum Ende der Folge: die Wiedergabe hält am Ende an", () => {
    h.rest = 120;
    bisFolgenende();
    expect(lauf.folgenende).toBe(true);
    expect(h.halt?.()).toBe(true);
    aus();
    expect(h.halt?.()).toBe(false);
  });

  it("endet das Hören, endet der Timer", () => {
    starten(30);
    hoerenGeaendert(false);
    expect(laeuft()).toBe(false);
  });

  it("von selbst nur im Zeitraum", () => {
    planSetzen({ vonSelbst: true });
    hoerenGeaendert(true, new Date(2026, 10, 29, 23, 0));
    expect(laeuft()).toBe(true);                  // 23:00 liegt zwischen 22:00 und 05:00
    hoerenGeaendert(false);
    hoerenGeaendert(true, new Date(2026, 10, 29, 14, 0));
    expect(laeuft()).toBe(false);
    planSetzen({ vonSelbst: false });
    hoerenGeaendert(true, new Date(2026, 10, 29, 23, 0));
    expect(laeuft()).toBe(false);
  });

  it("der Plan bleibt im Gerät, Unbekanntes fällt auf die Vorgabe", () => {
    planSetzen({ minuten: 45, leiser: 120 });
    expect(JSON.parse(localStorage.getItem("radiohub_einschlafen")!)).toMatchObject({ minuten: 45, leiser: 120 });
    expect(planPruefen({ minuten: 7, leiser: -1, von: "25:00", vonSelbst: "ja" })).toEqual({ minuten: 30, leiser: 60, vonSelbst: false, von: "22:00", bis: "05:00" });
    expect(plan.minuten).toBe(45);
  });
});
