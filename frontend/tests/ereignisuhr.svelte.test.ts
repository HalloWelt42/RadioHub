import { flushSync } from "svelte";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { SILVESTER_VORGABE } from "../src/lib/ereignisse/ablage";

const liste = vi.hoisted(() => vi.fn());
vi.mock("../src/lib/ereignisse/show/vorrat", () => ({ vorratLaden: async (melden: (a: number) => void) => melden(1) }));
vi.mock("$ziel/ereignisse", () => ({ ereignisablage: { liste } }));
import { ereignisse } from "../src/lib/ereignisse/stand.svelte";

const warten = async () => { for (let i = 0; i < 50; i++) await Promise.resolve(); flushSync(); };

describe("Uhr der Ereignisse", () => {
  beforeEach(() => { vi.useFakeTimers({ now: new Date(2026, 11, 23, 12) }); liste.mockReset().mockImplementation(async () => [{ ...SILVESTER_VORGABE }]); });
  afterEach(() => { vi.useRealTimers(); });

  it("stößt sich in einem $effect nicht selbst an, auch nicht mit einer Vorschau", async () => {
    const aufraeumen = $effect.root(() => { $effect(() => ereignisse.starten()); });
    flushSync(); await warten();
    await ereignisse.vorschauZeigen({ ...SILVESTER_VORGABE });
    flushSync();
    for (let i = 0; i < 20; i++) await warten();
    for (let i = 0; i < 12; i++) { vi.advanceTimersByTime(1000); await warten(); }
    expect(ereignisse.countdown?.rest).toBeLessThan(0);
    expect(liste).toHaveBeenCalledTimes(1);
    aufraeumen();
  });
});
