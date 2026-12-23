// Was ist neu (RAD-199): was nach der letzten Bestätigung kommt, je Ausgabe, und Basic mit Sternen aus der eigenen Seite.
import { describe, expect, it, vi } from "vitest";
import { BrowserNeuesablage } from "../src/lib/neues/ablage";
import { EINTRAEGE, neuePunkte, type Eintrag } from "../src/lib/neues/eintraege";
import de from "../src/lib/locales/neues/de.js";

const E: Eintrag[] = [
  { id: "2027-02-01", punkte: [{ symbol: "fa-c", text: "c" }] },
  { id: "2027-01-01", punkte: [{ symbol: "fa-b", text: "b", nur: "pro" }, { symbol: "fa-b", text: "b2" }] },
  { id: "2026-12-01", punkte: [{ symbol: "fa-a", text: "a" }] },
];
const texte = (b: string | null, a: "pro" | "basic") => neuePunkte(b, a, E).map((p) => p.text);

describe("Was ist neu", () => {
  it("zeigt alles seit der Bestätigung, ohne Bestätigung nur das Neueste", () => {
    expect(texte("2026-12-01", "pro")).toEqual(["c", "b", "b2"]);
    expect(texte("2026-12-01", "basic")).toEqual(["c", "b2"]);
    expect(texte(null, "pro")).toEqual(["c"]);
    expect(texte("2027-02-01", "pro")).toEqual([]);
  });
  it("Einträge sind geordnet, kurz und haben Texte", () => {
    expect(EINTRAEGE.map((e) => e.id)).toEqual(EINTRAEGE.map((e) => e.id).sort().reverse());
    for (const p of EINTRAEGE.flatMap((e) => e.punkte)) expect((de as Record<string, string>)[`p_${p.text}`]?.length ?? 0, p.text).toBeGreaterThan(5);
    for (const e of EINTRAEGE) expect(e.punkte.length).toBeLessThanOrEqual(5);
    for (const p of EINTRAEGE.flatMap((e) => e.punkte)) expect((de as Record<string, string>)[`p_${p.text}`].length).toBeLessThanOrEqual(90);
  });
  it("Basic: beim ersten Besuch ist nichts neu", async () => {
    const m = new Map<string, string>();
    const a = new BrowserNeuesablage({ lesen: (k) => m.get(k) ?? null, schreiben: (k, w) => void m.set(k, w) } as never, "1.0.0", "/sterne.json", false);
    expect(neuePunkte(await a.bestaetigt(), "basic")).toEqual([]);
  });
  it("Basic merkt sich Bestätigung und Sterne", async () => {
    const m = new Map<string, string>(), holen = vi.fn(async () => new Response(JSON.stringify({ sterne: 5 })));
    const a = new BrowserNeuesablage({ lesen: (k) => m.get(k) ?? null, schreiben: (k, w) => void m.set(k, w) } as never, "1.0.0", "/sterne.json", true, holen);
    expect(await a.bestaetigt()).toBeNull();
    await a.bestaetigen("2027-01-01");
    expect(await a.bestaetigt()).toBe("2027-01-01");
    expect((await a.lage()).sterne).toBe(5);
    holen.mockRejectedValueOnce(new Error("kein Netz"));
    expect((await a.lage()).sterne).toBeNull();
    holen.mockResolvedValueOnce(new Response("fehlt", { status: 404 }));
    expect((await a.lage()).sterne).toBeNull();
  });
});
