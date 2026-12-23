import { describe, expect, it } from "vitest";
import { drehbuch, ruhig, SHOW_S, VORSPIEL_S } from "../src/lib/ereignisse/show/regie";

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
  it("braucht nie mehr Plätze, als die Bühne hat", () => {
    for (let t = -VORSPIEL_S; t < SHOW_S; t += .1) expect(plan.filter((s) => s.zeit <= t && t - s.zeit < s.dauer).length).toBeLessThanOrEqual(PLAETZE);
  });
  it("lässt den Himmel nach dem großen Moment nie leer", () => {
    for (let t = 0; t < SHOW_S - 2; t += .25) expect(plan.filter((s) => s.art !== "rakete" && s.zeit <= t && t - s.zeit < s.dauer).length, `bei ${t} s`).toBeGreaterThan(1);
  });
  it("ruhiger Himmel davor: stückweise abgefragt dieselben Salven", () => {
    const stueck = [ruhig(-300, -200), ruhig(-200, -100)].flat().map((s) => s.zeit).sort(), ganz = ruhig(-300, -100).map((s) => s.zeit).sort();
    expect(stueck).toEqual(ganz); expect(ganz.length).toBeGreaterThan(40);
  });
});
