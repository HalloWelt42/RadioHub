// Teilen (RAD-171): Links auf Basic für Sender und Stellen einer Folge; was der Link trägt, liest die Basic genau so
// zurück; Ab und Bis bleiben in Ordnung; fremde Felder im Suchteil bleiben stehen.
import { describe, expect, it } from "vitest";
import { stellenzeit, teilEntfernen, teilLesen, teilLink } from "../src/lib/teilen";

const BASIS = "https://beispiel.test/RadioHub";
const lies = (link: string) => {
  const u = new URL(link);
  return teilLesen(u.pathname.replace("/RadioHub", ""), u.search);
};

describe("Teilen", () => {
  it("Sender führt auf Basic und kommt zurück", () => {
    const link = teilLink({ art: "sender", uuid: "78012206-1aa1-11e9" }, BASIS);
    expect(link).toBe(`${BASIS}/radio/78012206-1aa1-11e9?geteilt`);
    expect(lies(link)).toEqual({ art: "sender", uuid: "78012206-1aa1-11e9" });
  });

  it("Stelle trägt Feed, guid, ab und bis", () => {
    const ziel = { art: "stelle" as const, feed: "https://feed.test/a?x=1&y=2", guid: "tag:folge/7#1", ab: 1346, bis: 1646 };
    expect(lies(teilLink(ziel, BASIS))).toEqual(ziel);
  });

  it("Bis gilt nur nach Ab", () => {
    const ohneAb = teilLink({ art: "stelle", feed: "https://f.test", guid: "g", ab: null, bis: 90 }, BASIS);
    expect(ohneAb).not.toContain("bis=");
    const verkehrt = teilLink({ art: "stelle", feed: "https://f.test", guid: "g", ab: 100, bis: 50 }, BASIS);
    expect(verkehrt).toContain("ab=100");
    expect(verkehrt).not.toContain("bis=");
  });

  it("nimmt nur saubere Angaben an", () => {
    expect(teilLesen("/radio/abc", "")).toBeNull();
    expect(teilLesen("/podcasts", "?geteilt&feed=javascript:x&folge=g")).toBeNull();
    expect(teilLesen("/podcasts", "?geteilt&feed=https://f.test")).toBeNull();
    expect(teilLesen("/podcasts", "?geteilt&feed=https://f.test&folge=g&ab=-5&bis=1e9")).toEqual({ art: "stelle", feed: "https://f.test", guid: "g", ab: null, bis: null });
  });

  it("entfernt nur die eigenen Felder", () => {
    expect(teilEntfernen("?geteilt&feed=a&folge=b&ab=1&bis=2&verzeichnis=1")).toBe("?verzeichnis=1");
    expect(teilEntfernen("?geteilt")).toBe("");
  });

  it("Zeit der Stelle", () => {
    expect(stellenzeit(0)).toBe("0:00");
    expect(stellenzeit(1346)).toBe("22:26");
    expect(stellenzeit(3969)).toBe("1:06:09");
  });
});
