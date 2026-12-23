import { afterEach, describe, expect, it, vi } from "vitest";
import { SEITE, SEITE_KURZ, seiteTeilen } from "../src/lib/weitergeben";

const geraet = (share: unknown, writeText = vi.fn().mockResolvedValue(undefined)) => {
  vi.stubGlobal("navigator", { share, clipboard: { writeText } });
  return writeText;
};
afterEach(() => vi.unstubAllGlobals());

describe("RadioHub weitergeben", () => {
  it("teilt die Webseite über das Gerät", async () => {
    const share = vi.fn().mockResolvedValue(undefined);
    const kopiert = geraet(share);
    expect(await seiteTeilen()).toBe("geteilt");
    expect(share).toHaveBeenCalledWith({ title: "RadioHub", url: SEITE });
    expect(kopiert).not.toHaveBeenCalled();
    expect(SEITE_KURZ).toBe("hallowelt42.github.io/RadioHub");
  });
  it("kopiert den Link, wenn das Gerät kein Teilen hat oder es ablehnt", async () => {
    const ohne = geraet(undefined);
    expect(await seiteTeilen()).toBe("kopiert");
    expect(ohne).toHaveBeenCalledWith(SEITE);
    geraet(vi.fn().mockRejectedValue(Object.assign(new Error("nein"), { name: "NotAllowedError" })));
    expect(await seiteTeilen()).toBe("kopiert");
  });
  it("tut nach einem Abbruch nichts weiter", async () => {
    const kopiert = geraet(vi.fn().mockRejectedValue(Object.assign(new Error("ab"), { name: "AbortError" })));
    expect(await seiteTeilen()).toBe("abgebrochen");
    expect(kopiert).not.toHaveBeenCalled();
  });
  it("meldet, wenn auch das Kopieren nicht geht", async () => {
    geraet(undefined, vi.fn().mockRejectedValue(new Error("zu")));
    expect(await seiteTeilen()).toBe("fehler");
  });
});
