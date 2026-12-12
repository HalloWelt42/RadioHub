// Teilen-Fenster (RAD-174): wo kein Ausschnitt geht, schaltet "Bereich als Link" Ab und Bis ein; Teilen der Datei
// meldet echte Fehler, nimmt Abbrechen hin und versucht die Datei allein, wenn das Gerät Datei und Text ablehnt.
import { afterEach, describe, expect, it, vi } from "vitest";

const folge = { id: 1, guid: "g", title: "Folge", duration: 3600, podcast: { feed_url: "https://f.example/feed", title: "Pod" } };
vi.mock("../src/spieler/app", () => ({ app: { playerMode: "podcast", currentEpisode: folge, currentStation: null } }));
vi.mock("../src/spieler/tonelement", () => ({ tonelement: () => ({ currentTime: 120, duration: 3600, pause() {} }) }));
vi.mock("$ziel/podcasts", () => ({ ausschnittquelle: { pruefen: async () => "server", schneiden: async () => { throw new Error("nein"); } } }));

const t = await import("../src/spieler/teilen.svelte");

const datei = () => { t.ausschnitt.datei = new File([new Uint8Array(4)], "a.mp3", { type: "audio/mpeg" }); };
const fehler = (name: string) => Object.assign(new Error(name), { name });

afterEach(() => { vi.unstubAllGlobals(); t.ausschnitt.datei = null; });

describe("Bereich als Link", () => {
  it("schaltet Ab und Bis ein und bleibt beim Link", () => {
    t.umschalten();
    expect([t.teilen.mitAb, t.teilen.mitBis]).toEqual([true, false]);
    t.bereichWaehlen();
    expect([t.ausschnitt.art, t.teilen.mitAb, t.teilen.mitBis, t.teilen.ab, t.teilen.bis]).toEqual(["link", true, true, 120, 420]);
    expect(t.link()).toContain("&ab=120&bis=420");
  });
});

describe("Datei teilen", () => {
  it("Abbrechen ist kein Fehler", async () => {
    datei();
    const share = vi.fn().mockRejectedValue(fehler("AbortError"));
    vi.stubGlobal("navigator", { share });
    await expect(t.dateiTeilen("Folge")).resolves.toBeUndefined();
    expect(share).toHaveBeenCalledTimes(1);
  });
  it("lehnt das Gerät Datei und Text ab, geht die Datei allein", async () => {
    datei();
    const share = vi.fn().mockRejectedValueOnce(fehler("NotAllowedError")).mockResolvedValueOnce(undefined);
    vi.stubGlobal("navigator", { share });
    await t.dateiTeilen("Folge");
    expect(share.mock.calls[1][0]).toEqual({ files: [t.ausschnitt.datei] });
  });
  it("scheitert auch das, kommt der Fehler bei der Oberfläche an", async () => {
    datei();
    vi.stubGlobal("navigator", { share: vi.fn().mockRejectedValue(fehler("NotAllowedError")) });
    await expect(t.dateiTeilen("Folge")).rejects.toThrow("NotAllowedError");
  });
});
