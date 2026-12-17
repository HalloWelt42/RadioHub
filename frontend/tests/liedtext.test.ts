import { describe, expect, it } from "vitest";
import { aktuelleZeile } from "../src/lib/musik/liedtext";

describe("mitlaufender Liedtext", () => {
  const zeilen = [{ ab: 10, text: "eins" }, { ab: 14, text: "zwei" }, { ab: 20, text: "drei" }];
  it("vor der ersten Zeile ist keine dran", () => expect(aktuelleZeile(zeilen, 5)).toBe(-1));
  it("eine Zeile gilt etwas vor ihrem Beginn", () => expect(aktuelleZeile(zeilen, 13.8)).toBe(1));
  it("bis zur nächsten bleibt sie", () => expect(aktuelleZeile(zeilen, 19)).toBe(1));
  it("nach der letzten bleibt die letzte", () => expect(aktuelleZeile(zeilen, 300)).toBe(2));
  it("ohne Zeitmarken keine", () => expect(aktuelleZeile([{ ab: null, text: "x" }], 50)).toBe(-1));
});
