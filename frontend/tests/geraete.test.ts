import { describe, expect, it } from "vitest";
import { kompakt, musikPaket, MUSIK_NACHHER, MUSIK_VORHER, paketJetzt, zustandJetzt } from "../src/spieler/geraetepaket";
import type { AppZustand } from "../src/spieler/app";

const stand = (teil: Partial<AppZustand>): AppZustand => ({ isPlaying: true, isPaused: false, currentStation: null, currentEpisode: null,
  currentRecording: null, streamTitle: null, volume: 70, ...teil } as AppZustand);

describe("Übergabe im Radio (RAD-18)", () => {
  it("lange Texte und verschachtelte Teile reisen nicht mit", () => {
    expect(kompakt({ id: 7, title: "Folge", description: "x".repeat(600), podcast: { id: 1 } })).toEqual({ id: 7, title: "Folge" });
  });
  it("meldet, was spielt, und packt die Quelle mit Stelle", () => {
    const folge = stand({ currentEpisode: { id: 7, title: "Folge", podcast: { id: 3, title: "Abo" } } });
    expect(zustandJetzt(folge)).toEqual({ art: "folge", titel: "Folge", untertitel: "Abo", laeuft: true, kennung: "", bild: "", lautstaerke: 70 });
    expect(paketJetzt(folge, 61)).toEqual({ art: "folge", folge: { id: 7, title: "Folge" }, podcast: { id: 3, title: "Abo" }, stelle: 61 });
    const sender = stand({ currentStation: { uuid: "u1", name: "MANGORADIO" }, isPaused: true });
    expect(zustandJetzt(sender)).toEqual({ art: "sender", titel: "MANGORADIO", untertitel: "", laeuft: false, kennung: "u1", bild: "", lautstaerke: 70 });
    expect(paketJetzt(sender, 99)).toEqual({ art: "sender", sender: { uuid: "u1", name: "MANGORADIO" }, stelle: 0 });
    expect(zustandJetzt(stand({ isPlaying: false, currentStation: { uuid: "u1", name: "M" } }))).toBeNull();
    expect(paketJetzt(stand({ isPlaying: false }))).toBeNull();
  });
  it("Musik meldet sich als Musik und nimmt einen Ausschnitt ihrer Reihe mit (RAD-182)", () => {
    const reihe = Array.from({ length: 1000 }, (_, i) => ({ path: `musik:${i}`, name: `T${i}`, station_name: "K", duration: 200, playUrl: `u${i}`,
      source: "musik", quellePfad: "/musik/kuenstler/k", album_id: "a" }));
    const s = stand({ currentRecording: reihe[300] as never, recordingPlaylist: reihe as never });
    expect(zustandJetzt(s)).toMatchObject({ art: "musik", titel: "T300", untertitel: "K" });
    const p = paketJetzt(s, 42)!;
    expect(p.art).toBe("musik");
    expect(p.musik!.titel).toHaveLength(MUSIK_VORHER + 1 + MUSIK_NACHHER);
    expect(p.musik!.titel[p.musik!.aktuell]).toEqual({ path: "musik:300", name: "T300", station_name: "K", duration: 200, quellePfad: "/musik/kuenstler/k", album_id: "a" });
    expect(p.stelle).toBe(42);
    expect(musikPaket(reihe.slice(0, 3), reihe[0]).musik).toMatchObject({ aktuell: 0 });
    expect(musikPaket([], reihe[5]).musik!.titel.map((t) => t.path)).toEqual(["musik:5"]);
  });
});
