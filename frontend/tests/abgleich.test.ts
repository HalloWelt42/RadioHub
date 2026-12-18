import { describe, expect, it } from "vitest";
import { abgleichAlsLrc, zeitenVerteilen, zeitText } from "../src/lib/musik/abgleich";

describe("Liedtext abgleichen (RAD-182)", () => {
  it("schreibt Zeiten als mm:ss.cc", () => {
    expect(zeitText(0)).toBe("00:00.00");
    expect(zeitText(73.456)).toBe("01:13.46");
    expect(zeitText(59.999)).toBe("01:00.00");
  });

  it("rechnet den Versatz ein und nie unter null", () => {
    expect(abgleichAlsLrc([{ ab: 0.05, text: "a" }, { ab: 10, text: "b" }], -0.1)).toBe("[00:00.00]a\n[00:09.90]b");
  });

  it("sortiert nach Zeit, wenn alle Zeilen eine haben", () => {
    expect(abgleichAlsLrc([{ ab: 5, text: "zwei" }, { ab: 1, text: "eins" }], 0)).toBe("[00:01.00]eins\n[00:05.00]zwei");
  });

  it("bleibt ohne jede Zeit reiner Text", () => {
    expect(abgleichAlsLrc([{ ab: null, text: "a" }, { ab: null, text: "b" }], 0.5)).toBe("a\nb");
  });

  it("verliert keine Zeile: ohne Zeit verteilt zwischen den Nachbarn, davor ab 0, dahinter im mittleren Abstand", () => {
    const z = (ab: number | null, text: string) => ({ ab, text });
    expect(zeitenVerteilen([z(null, "a"), z(4, "b"), z(null, "c"), z(null, "d"), z(10, "e"), z(null, "f")]).map((x) => x.ab))
      .toEqual([2, 4, 6, 8, 10, 12]);
    expect(zeitenVerteilen([z(10, "a"), z(null, "b")]).map((x) => x.ab)).toEqual([10, 13]);
    expect(abgleichAlsLrc([z(1, "a"), z(null, "b"), z(3, "c")], 0.1)).toBe("[00:01.10]a\n[00:02.10]b\n[00:03.10]c");
  });
});
