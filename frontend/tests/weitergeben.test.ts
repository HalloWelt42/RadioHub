import { afterEach, describe, expect, it, vi } from "vitest";
import { BASIC_ADRESSE } from "../src/lib/ausgabe";
import { COUNTDOWN, kurz, RADIOHUB, seiteTeilen } from "../src/lib/weitergeben";

const geraet = (share: unknown, writeText = vi.fn().mockResolvedValue(undefined)) => {
  vi.stubGlobal("navigator", { share, clipboard: { writeText } });
  return writeText;
};
afterEach(() => vi.unstubAllGlobals());

describe("RadioHub weitergeben", () => {
  it("teilt die Webseite über das Gerät", async () => {
    const share = vi.fn().mockResolvedValue(undefined);
    const kopiert = geraet(share);
    expect(await seiteTeilen(RADIOHUB)).toBe("geteilt");
    expect(share).toHaveBeenCalledWith({ title: "RadioHub", url: RADIOHUB.adresse });
    expect(kopiert).not.toHaveBeenCalled();
    expect(kurz(COUNTDOWN)).toBe("hallowelt42.github.io/Countdown");
    expect(RADIOHUB.adresse).toBe(`${BASIC_ADRESSE}/`);
  });
  it("kopiert den Link, wenn das Gerät kein Teilen hat oder es ablehnt", async () => {
    const ohne = geraet(undefined);
    expect(await seiteTeilen(RADIOHUB)).toBe("kopiert");
    expect(ohne).toHaveBeenCalledWith(RADIOHUB.adresse);
    geraet(vi.fn().mockRejectedValue(Object.assign(new Error("nein"), { name: "NotAllowedError" })));
    expect(await seiteTeilen(RADIOHUB)).toBe("kopiert");
  });
  it("tut nach einem Abbruch nichts weiter", async () => {
    const kopiert = geraet(vi.fn().mockRejectedValue(Object.assign(new Error("ab"), { name: "AbortError" })));
    expect(await seiteTeilen(RADIOHUB)).toBe("abgebrochen");
    expect(kopiert).not.toHaveBeenCalled();
  });
  it("meldet, wenn auch das Kopieren nicht geht", async () => {
    geraet(undefined, vi.fn().mockRejectedValue(new Error("zu")));
    expect(await seiteTeilen(RADIOHUB)).toBe("fehler");
  });
});
