import { describe, expect, it } from "vitest";
import { bildMitKante, bildquellen } from "../src/lib/vorschaubild";

describe("Vorschaubild", () => {
  it("hängt die Kante an eigene Bilder, auch hinter eine vorhandene Angabe", () => {
    expect(bildMitKante("/api/musik/alben/a1/bild", 160)).toBe("/api/musik/alben/a1/bild?kante=160");
    expect(bildMitKante("/api/musik/kuenstler/k1/bild?v=3", 480)).toBe("/api/musik/kuenstler/k1/bild?v=3&kante=480");
    expect(bildquellen("/api/podcasts/episodes/7/image").srcset).toBe("/api/podcasts/episodes/7/image?kante=160 160w, /api/podcasts/episodes/7/image?kante=480 480w, /api/podcasts/episodes/7/image?kante=960 960w");
  });
  it("nennt eine feste Breite, nie auto (sonst Eigenhöhe 150 und leere Kacheln)", () => {
    expect(bildquellen("/api/musik/alben/a1/bild", 48).sizes).toBe("48px");
    expect(bildquellen("/api/musik/alben/a1/bild").sizes).not.toContain("auto");
  });
  it("lässt fremde Adressen und andere Wege unberührt", () => {
    for (const a of ["https://beispiel.example/cover.jpg", "/api/favicon/x", "data:image/png;base64,AA"]) expect(bildquellen(a)).toEqual({ src: a });
  });
});
