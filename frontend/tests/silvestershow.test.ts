import { describe, expect, it } from "vitest";
import { ART, drehbuch, ruhig, SHOW_S, VORSPIEL_S } from "../src/lib/ereignisse/show/regie";

const PLAETZE = 72;
const plan = drehbuch("2027");

describe("Drehbuch der Silvestershow", () => {
  it("ist bei gleicher Saat überall gleich und nach Zeit geordnet", () => {
    expect(drehbuch("2027")).toEqual(plan);
    expect(plan.every((s, i) => !i || s.zeit >= plan[i - 1].zeit)).toBe(true);
    expect(plan[0].zeit).toBeGreaterThanOrEqual(-VORSPIEL_S);
    expect(plan[plan.length - 1].zeit).toBeLessThan(SHOW_S);
  });
  it("schreibt zehn bis eins, dann den Text und einmal den Urheber", () => {
    expect(plan.filter((s) => s.art === "schrift").map((s) => s.text)).toEqual(["10", "9", "8", "7", "6", "5", "4", "3", "2", "1", "2027", "Created by HalloWelt42"]);
  });
  it("behält bei jeder Dauer Vorspiel und Auftakt und endet mit demselben Schluss", () => {
    const lang = drehbuch("2027", 600), bis = (l: typeof plan, t: number) => l.filter((s) => s.zeit < t);
    expect(bis(lang, 40)).toEqual(bis(plan, 40));
    expect(lang.filter((s) => s.text?.startsWith("Created")).map((s) => Math.round(s.zeit))).toEqual([595]);
    expect(drehbuch("2027", 20)).toEqual(plan);
  });
  it("bringt in zehn Minuten jede Bauart und viele Serienknaller und Heuler", () => {
    const lang = drehbuch("2027", 600), zahl = (art: string) => lang.filter((s) => s.art === art).length;
    for (const art of Object.keys(ART)) expect(zahl(art), art).toBeGreaterThan(0);
    expect(zahl("knaller")).toBeGreaterThan(300);
    expect(zahl("heuler")).toBeGreaterThan(10);
  });
  it("lässt vor allem die ersten Raketen heulen, später nur noch einzelne", () => {
    const lang = drehbuch("2027", 600), heult = (von: number, bis: number) => lang.filter((s) => (s.pfeift || s.art === "heuler") && s.zeit >= von && s.zeit < bis).length / (bis - von) * 60;
    const zuerst = heult(-60, -30), spaeter = heult(60, 580);
    expect(zuerst).toBeGreaterThan(20); expect(spaeter).toBeGreaterThan(1); expect(zuerst).toBeGreaterThan(3 * spaeter);
    const einfache = lang.filter((s) => s.art === "rakete" && s.pfeift !== undefined && s.zeit < -30);
    expect(einfache.some((s) => !s.pfeift)).toBe(true);
  });
  // eine Salve belegt von der Zündung bis zum Ende einen Platz: sortiert nach Beginn und Ende statt jede Zeit einzeln
  it.each([60, 300, 600, 5400])("Show von %i s: nie mehr Plätze, als die Bühne hat, und nie leerer Himmel", (dauer) => {
    const lang = drehbuch("2027", dauer), ab = lang.map((s) => s.zeit), enden = lang.map((s) => s.zeit + s.dauer).sort((x, y) => x - y);
    let offen = 0, e = 0, meiste = 0;
    for (const t of ab) { offen++; while (enden[e] <= t) { e++; offen--; } meiste = Math.max(meiste, offen); }
    expect(meiste).toBeLessThanOrEqual(PLAETZE);
    const himmel = lang.filter((s) => s.art !== "rakete" && s.art !== "heuler"), belegt = new Uint16Array(dauer * 4);
    for (const s of himmel) for (let i = Math.max(0, Math.ceil(s.zeit * 4)); i < Math.min(belegt.length, (s.zeit + s.dauer) * 4); i++) belegt[i]++;
    const leer = [...belegt.slice(0, (dauer - 2) * 4)].flatMap((n, i) => (n < 2 ? [i / 4] : []));
    expect(leer).toEqual([]);
  });
  it("ruhiger Himmel davor: stückweise abgefragt dieselben Salven", () => {
    const stueck = [ruhig(-300, -200), ruhig(-200, -100)].flat().map((s) => s.zeit).sort(), ganz = ruhig(-300, -100).map((s) => s.zeit).sort();
    expect(stueck).toEqual(ganz); expect(ganz.length).toBeGreaterThan(40);
  });
});
